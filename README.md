# Introduction

# Building


```
( cd gadget-snap && snapcraft pack )
( cd kernel-snap && snapcraft pack )
( cd vcu-example-snap && snapcraft pack )
ubuntu-image snap image-definition/ubuntu-core24-kria.model \
  --snap kernel-snap/xilinx-kernel_6.8.0-1043-xilinx_arm64.snap \
  --snap gadget-snap/amd-kria_24-1_arm64.snap \ 
  --comp kernel-snap/xilinx-kernel+xilinx-vcu.comp \
  --snap vcu-example-snap/vcu-example_0.12-0xlnx2_arm64.snap
```
# Installing

# Testing

