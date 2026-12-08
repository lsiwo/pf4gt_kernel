# SPDX-License-Identifier: Apache-2.0
# Experimental AOSP product; vendor and board adaptation required.
$(call inherit-product, device/xiaomi/ingres/device.mk)

PRODUCT_NAME := reos_ingres
PRODUCT_DEVICE := ingres
PRODUCT_BRAND := POCO
PRODUCT_MODEL := POCO F4 GT
PRODUCT_MANUFACTURER := Xiaomi

PRODUCT_PACKAGES += ReShell ReAssistPreview
# ReAssistPreview requires the pinned research APK staged explicitly by stage_assist.py.
