#!/bin/bash
check() { return 0; }
depends() { echo base; }
installkernel() {
    instmods -o spi-hid surface_aggregator surface_aggregator_registry surface_hid \
        i2c_hid_of hid_multitouch qcom_q6v5_pas qcom_pmic_glink \
        qcom_battmgr qcom_pd_mapper qcom_rmtfs_mem qcom_smem_state \
        msm dispcc-x1e80100 gpucc-x1e80100 panel-edp panel-simple \
        phy-qcom-edp qcom_apr qrtr qrtr-smd \
        nvme phy_qcom_qmp_pcie dwc3_qcom xhci_plat_hcd usb_storage uas
}
install() {
    local dir=/usr/lib/firmware/updates/qcom/x1e80100/microsoft
    local fw
    for fw in "$dir"/*.mbn "$dir"/*.elf "$dir"/*.jsn; do
        [[ ! -f $fw ]] || inst_simple "$fw"
    done
    # The GPU's firmware is needed before the real root can be reached.
    # DT-selected files and GPU microcode are not reliably inferred by modinfo.
    for fw in /usr/lib/firmware/qcom/gen70500_sqe.fw{,.xz,.zst} \
              /usr/lib/firmware/qcom/gen70500_gmu.bin{,.xz,.zst}; do
        [[ ! -f $fw ]] || inst "$fw"
    done
    inst_multiple cp mkdir
    inst_hook pre-pivot 50 "$moddir/copy.sh"
}
