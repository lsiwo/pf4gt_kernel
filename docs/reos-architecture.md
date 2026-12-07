# Re:OS — архитектура системы
*by lsiwo*

ТЗ 1.3. Re:OS — общая операционная система, Re:Kernel — ядро и аппаратные ресурсы, Re:SU — управляемые владельцем привилегии. Первое устройство POCO F4 GT / ingres. Это новая линия разработки, не готовая ROM. Не менять существующие R1 gates ядра. Не обещать запуск всех приложений на любом оборудовании.

## Слои
- Hardware/Firmware и платформенные BSP: адаптеры SM8450, далее ARM64/x86-64/RISC-V и другие архитектуры при наличии драйверов.
- Re:Kernel: Linux/GKI, планировщики, память, storage, I/O, безопасность, адаптивное управление ресурсами.
- Platform services: HAL, Android Binder/ART/Bionic, compositor, storage, media, power, network, accessibility, lifecycle. Первоначально сохранить совместимый Android userspace; современные AOSP/LineageOS кандидаты сравнить по поддержке конкретной ROM/драйверов, безопасности и лицензиям. Не фиксировать неподтвержденную версию.
- Re:SU: отдельный owner-authorized привилегированный backend. Обычная ОС и приложения не требуют root; отказ по умолчанию, signed manager, аудит и отзыв.
- Re:OS Core: versioned capability and service contracts, permission mediation, settings, app lifecycle, update/recovery, system health, logs with privacy, local-first services. Реестр возможностей не является security boundary; реальная авторизация через платформенные механизмы.
- Re:OS UI: единая оболочка с launcher, settings, notifications, window management, adaptive touch/desktop UX, accessibility. Собственная визуальная идентичность; пока без утвержденного дизайна.
- Universal AI: isolated model runtimes and CPU/GPU/NPU/DSP backends; модель/оператор/версия, explicit fallback, resource limits, privacy and verified licenses. Не интерпретировать модели в ядре.
- Compatibility: Android APK, Linux ELF/POSIX и контейнеры, Windows user-mode API/ISA translation; нативная поддержка только на совместимом железе, проверка приложений и API. Не обещать закрытые драйверы Windows, DRM, anti-cheat или сертификацию.
- SDK: stable public APIs, adapters, versioning, testing and developer documentation. Separate platform-specific dependencies from reusable services.

## Этапы
Foundation: выбрать и собрать совместимое ядро/ROM, KMI/HAL/периферия, verified boot/recovery strategy, SELinux, baseline hardware tests. Kernel R1 remains separate.
Preview: первая экспериментальная Re:OS ROM для ingres после Foundation; загрузка, Android приложения, базовая оболочка, разрешения, подключение Re:SU, recovery/update validation. Собственные сервисы заменяют исходные по одному после тестов.
Expansion: Adaptive Runtime, AI CPU/GPU/NPU при доступности, Linux containers, Windows translation, расширенный SDK. Затем независимая пользовательская среда и портирование на другие классы устройств.
Release: отдельные OS acceptance gates: воспроизводимая ROM, обновление/rollback, пользовательские данные и разрешения, камера/связь/аудио/дисплей/зарядка, безопасность, доступность, устойчивость. Критерии ядра TH-01 и остальные сохраняются. Никаких прошиваемых артефактов без проверки устройства.

## Реализованный первый контракт
reos/platforms/ingres.json — декларативные возможности платформы и зависимости. Статусы planned/research/verified/unsupported. reos/capabilities.py — host-only проверка графа, запрет циклов/неизвестных зависимостей/подтверждений без evidence, отчет блокеров по этапам. Evidence strings — ссылки для последующего review, а не криптографическое доказательство. Начальные возможности не отмечены verified. Это не Android runtime и не драйвер. CI тестирует синтетические сценарии.

Run:
python3 reos/capabilities.py reos/platforms/ingres.json --stage preview --validate-only
python3 reos/tests/test_capabilities.py

Initial monorepo layout chosen for coordinated R1 development. Later split into repositories if warranted; no separate repo or ROM build created by this change.

## Собственные названия
Re:OS Core → Re:Core; Adaptive Runtime → Re:Adapt. Названия остальных подсистем, их стабильные ID, область применения и стадии разработки приведены в [едином реестре 1.0](technology-names.md). Имена исходных upstream-проектов и лицензии не меняются.

## Re:Core service contract (preview research branch)
The host-side `reos/service_plan.py` joins the existing capability graph with `reos/services/ingres.json`. It validates bounded service dependencies, evidence declarations, stage restrictions and platform-managed privileges, and produces an ordered eligibility plan with explicit blockers. Initial contracts: health, settings, app lifecycle, update/recovery, Re:Shell launcher, Re:Adapt telemetry. All are planned or prototype; no service is marked validated. No process launching, permission grants, Android implementation, UI or ROM image. Ten synthetic tests and a dedicated preview branch CI workflow are added; execution pending. The 5.10.269 FullLTO build and same-run ABI comparison succeeded (47924290482), but device boot and vendor KMI are still unverified. Kernel R1 gates remain unchanged.
