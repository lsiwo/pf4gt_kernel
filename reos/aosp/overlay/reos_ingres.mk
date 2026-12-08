# SPDX-License-Identifier: Apache-2.0
# Experimental AOSP product; vendor and board adaptation required.
$(call inherit-product, device/xiaomi/ingres/device.mk)

PRODUCT_NAME := reos_ingres
PRODUCT_DEVICE := ingres
PRODUCT_BRAND := POCO
PRODUCT_MODEL := POCO F4 GT
PRODUCT_MANUFACTURER := Xiaomi

PRODUCT_PACKAGES += ReShell ReAssistPreview
PRODUCT_PACKAGES += ReDevice
# ReAssistPreview requires the pinned research APK staged explicitly by stage_assist.py.

# Device-specific layout; do not modify Generic.kl or unrelated keyboards.
PRODUCT_COPY_FILES += \
    vendor/lsiwo/reos/keylayout/xm_gamekey.kl:$(TARGET_COPY_OUT_VENDOR)/usr/keylayout/xm_gamekey.kl
