# Building the Gadget Snap

ALSO ADD NOTE ABOUT WHY HOW AND WHERE TO ADD SLOTS


## What we changed and why
TODO: well we added this to snapcraft.yaml and should explain it, and the gadget stays untouched so far

```yaml
slots:
  allegro:
    interface: custom-device
    custom-device: allegroIP
    devices:
      - /dev/allegroDecodeIP
      - /dev/allegroIP
      - /dev/dmaproxy
    files:
      write:
        - /dev/allegroDecodeIP
        - /dev/allegroIP
        - /dev/dmaproxy
    udev-tagging:
      - kernel: allegroDecodeIP
        subsystem: allegro_decode_class
      - kernel: allegroIP
        subsystem: allegro_encode_class
      - kernel: dmaproxy
        subsystem: char
```
