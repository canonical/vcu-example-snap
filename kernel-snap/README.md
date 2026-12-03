# Building the Kernel Snap

On arm64 machine or in an arm64 vm:
```
snapcraft pack
```

## What we changed and why

TODO: explain this stuff

```yaml
components:
  xilinx-vcu:
    type: kernel-modules
    summary: Xilinx VCU kernel modules and firmware
    description: DKMS Xilinx VCU modules and firmware blobs
```

```yaml
parts:
  xilinx-vcu:
    plugin: nil
    after: [kernel]
    build-packages:
      - dkms
      - software-properties-common
      - xilinx-vcu-modules
    stage-packages: [linux-firmware-xilinx-vcu]
    override-build: |
      KERNEL_RELEASE="$(basename $(ls "${CRAFT_STAGE}"/modules))"

      apt-get install -y linux-headers-"${KERNEL_RELEASE}"

      dkms build --no-depmod -k "${KERNEL_RELEASE}" xilinx-vcu-modules/2024.1

      # Copy across the built modules
      install -Dm0644 -t "${CRAFT_PART_INSTALL}"/lib/modules/"${KERNEL_RELEASE}"/updates/dkms/ \
        /var/lib/dkms/xilinx-vcu-modules/kernel-"${KERNEL_RELEASE}"-aarch64/module/*.ko

      # Firmware blobs are in CRAFT_PART_INSTALL from stage-packages
      mkdir -p "${CRAFT_PART_INSTALL}"/firmware
      mv "${CRAFT_PART_INSTALL}"/lib/firmware/* "${CRAFT_PART_INSTALL}"/firmware/

      depmod -b "${CRAFT_PART_INSTALL}" "${KERNEL_RELEASE}"

      craftctl set version="${KERNEL_RELEASE}"
      craftctl set grade="devel"
    organize:
      lib/firmware: (component/xilinx-vcu)/firmware
      lib/modules: (component/xilinx-vcu)/modules

```