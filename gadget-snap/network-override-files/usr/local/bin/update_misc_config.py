#!/usr/bin/python3
"""
Determines how many ethernet devices are present by counting files in /sys/class/net/ which match well-known ethernet name prefixes. A list of these is checked.

Searches for EEPROM devices matching /sys/bus/i2c/devices/1-005*/eeprom, where * is a number starting from 0,
and tries up to extracts MAC addresses from the first 10 found EEPROMs (50->59).

Will stop searching EEPROMS when it has found enough MAC addresses for all ethernet devices,
or when it has checked 10 EEPROMs.

Sets the MAC addresses for eth0, eth1, etc. based on the order they were found in the EEPROMs.
"""

import sys
import os
import subprocess


def read_bytes_from_file(_filename) -> bytes:
    """
    Reads the entire contents of a file as bytes.

    :param _filename: Path to the file to read.
    :return: The file contents as a bytes object.
    """
    with open(_filename, "rb") as f:
        return f.read()


def get_mac_address_multi_record_entry(data: bytes) -> bytes | None:
    """
    Parse IPMI FRU format to find the Xilinx MAC Address MultiRecord (type 0xD2).

    The header should consist of a FRU Header, describing the locations of various areas. The MAC addresses are stored in a MultiRecord area, with a known type of 0xd2.
    The FRU header is parsed to find the MultiRecord area, and then each record inside the MultiRecord is checked until either the Xilinx MAC record is found, or the end of the list is reached (known by bit 7 on byte 1 of MultiRecord header).

    - https://www.intel.com/content/dam/www/public/us/en/documents/specification-updates/ipmi-platform-mgt-fru-info-storage-def-v1-0-rev-1-3-spec-update.pdf

    - https://xilinx.github.io/kria-apps-docs/creating_applications/2022.1/build/html/docs/IPMI_EEPROM_design_guide.html#mac-addr-multirecords

    FRU Header format (8 bytes):
    - Byte 0: Format Version (0x01)
    - Byte 1: Internal Use Area offset (in multiples of 8 bytes, 0 = not present)
    - Byte 2: Chassis Info Area offset (in multiples of 8 bytes, 0 = not present)
    - Byte 3: Board Area offset (in multiples of 8 bytes, 0 = not present)
    - Byte 4: Product Area offset (in multiples of 8 bytes, 0 = not present)
    - Byte 5: MultiRecord Area offset (in multiples of 8 bytes, 0 = not present)
    - Byte 6: PAD
    - Byte 7: Common Header Checksum

    MultiRecord Entry format (5 byte header + data):
    - Byte 0: Record Type ID (0xD2 for Xilinx MAC)
    - Byte 1: Format (bit 7 = End of List, bits 6-0 = format version)
    - Byte 2: Record Length (length of data, not including header)
    - Byte 3: Record Checksum
    - Byte 4: Header Checksum
    - Bytes 5+: Record Data

    :param data: raw EEPROM bytes
    :return: the MAC address MultiRecord entry (including header), or None if not found
    """
    if len(data) == 0:
        return None

    # Check FRU format version
    if data[0] != 0x01:
        return None

    # Get MultiRecord Area offset (byte 5, in multiples of 8 bytes)
    multirecord_offset_multiplier = data[5]
    if multirecord_offset_multiplier == 0:
        return None

    multirecord_offset = multirecord_offset_multiplier * 8

    if multirecord_offset >= len(data):
        return None

    # Iterate through MultiRecord entries
    idx = multirecord_offset
    max_iterations = 50  # Safety limit

    for _ in range(max_iterations):
        if idx + 5 > len(data):  # Need at least header
            break

        record_type = data[idx]
        is_end_of_list = (data[idx + 1] & 0x80) != 0
        record_length = data[idx + 2]

        # Check if this is the Xilinx MAC Address record
        if record_type == 0xD2:
            # Return the entire record including header and data
            total_length = 5 + record_length
            if idx + total_length <= len(data):
                return data[idx : idx + total_length]
            else:
                return None

        # Move to next record
        idx += 5 + record_length

        if is_end_of_list:
            break

    return None


def get_macs_from_multi_record(mac_multi_record: bytes) -> list[str] | None:
    """
    Extract MAC addresses from Xilinx MAC Address MultiRecord entry.
    All mac address strings are validated before being appended.
    Invalid entries are skipped, but the function will still return valid MAC addresses if at least one is found.

    Input data should consist of a MultiRecord entry header followed by MAC Record Data as described below.

    MultiRecord Entry format (5 byte header + data):
    - Byte 0: Record Type ID (0xD2 for Xilinx MAC)
    - Byte 1: Format (bit 7 = End of List, bits 6-0 = format version)
    - Byte 2: Record Length (length of data, not including header)
    - Byte 3: Record Checksum
    - Byte 4: Header Checksum
    - Bytes 5+: Record Data

    Where the Record Data for Xilinx MAC Address MultiRecord is:
    - Bytes 0-2: IANA Enterprise Number (3 bytes) - for Xilinx: 0x00 0x00 0x31
    - Byte 3: Version (1 byte)
    - Bytes 4+: MAC addresses (6 bytes each)

    Reference: https://xilinx-wiki.atlassian.net/wiki/spaces/A/pages/1641152513/Kria+K26+SOM#FRU-EEPROM

    :param mac_multi_record: the complete MultiRecord entry including 5-byte header and data
    :return: list of MAC address strings in format "xx:xx:xx:xx:xx:xx", or None if invalid
    """
    if mac_multi_record is None:
        return None

    if (
        len(mac_multi_record) < 15
    ):  # Need at least header (5) + IANA (3) + version  (1) + 1 MAC (6)
        print("Error: MultiRecord entry is too short to contain valid MAC addresses")
        return None

    if mac_multi_record[5:9] != bytes([0xDA, 0x10, 0x00, 0x31]):
        print(
            "Error: IANA Enterprise Number and version number does not match Xilinx (0xda, 0x00 0x00 0x31)"
        )
        return None

    n_mac_addresses = (len(mac_multi_record) - 9) // 6
    mac_addresses = []
    for i in range(n_mac_addresses):
        start = 9 + i * 6
        mac_bytes = mac_multi_record[start : start + 6]
        # Convert to standard MAC format with colons
        mac_str = ":".join(f"{b:02x}" for b in mac_bytes)
        if validate_mac_addresses(mac_str):
            mac_addresses.append(mac_str)

    return mac_addresses if mac_addresses else None


def get_mac_from_data(data: bytes) -> list[str] | None:
    """

    :param data: raw bytes read from the EEPROM file
    :return: the first valid MAC address found, or None if no valid MAC address is
    """
    entry = get_mac_address_multi_record_entry(data)
    addresses = get_macs_from_multi_record(entry)
    return addresses


def validate_mac_addresses(mac: str) -> bool:
    """
    Check format: xx:xx:xx:xx:xx:xx where x is a hex digit

    :param mac: the string to check
    :return: True for valid format, False otherwise
    """
    if len(mac) != 17:
        return False

    parts = mac.split(":")
    if len(parts) != 6:
        return False
    for part in parts:
        if len(part) != 2:
            return False
        if not all(c in "0123456789abcdefABCDEF" for c in part):
            return False
    return True


def get_mac_addresses_from_file(_filename: str) -> list[str] | None:
    """
    Reads the EEPROM file, extracts the MAC address Multi entry,
    and returns all valid MAC addresses found in that entry.
    :param _filename: EEPROM file to read from
    :return: List of mac addresses found, or None if no valid MAC addresses were found
    """
    data = read_bytes_from_file(_filename)
    return get_mac_from_data(data)


def set_mac(dev: str, mac: str) -> bool:
    """
    Uses ip link set dev .... subprocesses in order to write the mac address to desired device.

    Note, ethernet devices here do not have well known names, so this will need to be patched.

    :param dev: device name, e.g. eth0, end1, etc.
    :param mac: mac address format: xx:xx:xx:xx:xx:xx where x is a hex digit
    :return: True if successful, False otherwise
    """
    print(f"Setting MAC Address for device `{dev}` to `{mac}`")

    result = subprocess.run(["ip", "link", "set", "dev", dev, "down"])
    if result.returncode != 0:
        print(f"Error: Failed to bring down device {dev}")
        return False

    result = subprocess.run(["ip", "link", "set", "dev", dev, "address", mac])
    if result.returncode != 0:
        print(f"Error: Failed to set MAC address for device {dev}")
        return False

    result = subprocess.run(["ip", "link", "set", "dev", dev, "up"])
    if result.returncode != 0:
        print(f"Error: Failed to bring up device {dev}")
        return False

    return True


def get_ethernet_devices(prefix: str) -> list[str]:
    """
    Finds all device names matching "prefix*" in /sys/class/net/
    Can be used to determine how many ethernet devices are present.

    :param prefix: the prefix to match, e.g. "eth"
    :return: list of ethernet device names
    """
    files = os.listdir("/sys/class/net/")
    devs = [s for s in files if s.startswith(prefix)]
    if devs:
        print(f"Found {devs} using prefix '{prefix}'")
    return devs


if __name__ == "__main__":
    devices = []
    # Using different common ethernet device name prefixes, find all devices.
    prefixes = ["eth", "end", "enx", "enp", "ens", "eno"]
    for prefix in prefixes:
        devices += get_ethernet_devices(prefix)

    n_devices = len(devices)

    if not devices or n_devices < 1:
        print(f"Error: No ethernet devices found with prefixes {prefixes}")
        sys.exit(1)

    eeproms_checked = 0
    macs = set()
    MAX_EEPROMS = 10

    # Using various eeprom file names, find enough mac addresses for all devices
    while len(macs) < n_devices and eeproms_checked < MAX_EEPROMS:
        filename = f"/sys/bus/i2c/devices/1-005{eeproms_checked}/eeprom"

        # Check if file exists before trying to read
        if not os.path.exists(filename):
            print(f"Warning: EEPROM file not found: {filename}")
            eeproms_checked += 1
            continue

        found_macs = get_mac_addresses_from_file(filename)
        if found_macs is None:
            print(f"Warning: no mac address entries found in {filename}")
        else:
            macs.update(found_macs)
            print(f"Found {len(found_macs)} MAC(s) in {filename}")

        eeproms_checked += 1

    # Check if we found enough MACs
    if len(macs) < n_devices:
        print(f"Error: Only found {len(macs)} MAC addresses for {n_devices} devices")
        sys.exit(1)

    # set the mac addresses in sorted order
    mac_list = sorted(macs)
    for idx, device in enumerate(devices):
        if not set_mac(device, mac_list[idx]):
            print(f"Error: Failed to set MAC address for device eth{idx}")
            sys.exit(1)
