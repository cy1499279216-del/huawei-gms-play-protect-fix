# 华为/鸿蒙及未认证安卓设备 Root 后解决「此设备未获得 Play 保护机制认证」指南（零全局副作用）

针对**华为 / 鸿蒙（HarmonyOS）设备及其他出厂无 GMS 授权的安卓设备**在 Root 并安装原生 GMS 后，一旦 Google Play 服务自动/手动更新，几乎所有接入谷歌登录的应用（Play 商店、Google、Gemini、YouTube、Google 相册、第三方谷歌登录等）全部弹出 **「此设备未获得 Play 保护机制认证」（`UncertifiedDeviceActivity`）** 的根治方案与验证工具。

> **实测验证环境**：Huawei MatePad 11 2021（`DBY-W09` / Snapdragon 865 / HarmonyOS 4.2 / Android 12 API 31）+ Magisk v27.0 + LiteGapps + PlayIntegrityFork v19 + 官方 LSPosed v2.2.3（API 102）+ Google Play 服务 `26.49.34` + 最新版 Play 商店。

---

## 一、为什么会出现这个弹窗？为什么老办法都失效了？

通过拆包 Google Play 服务的本地合规缓存文件：

```text
/data/data/com.google.android.gms/files/gmscompliance/shared/cache.pb
```

可以直接看到真正卡死认证的元凶：

1. **官网注册 GSF ID 经常无效**：在华为非认证机型 + 已解锁 Root 环境下，即使去 `google.com/android/uncertified/` 注册了 GSF ID，谷歌服务器在面对未认证硬件指纹与 `dev-keys` 时仍会下发未认证凭证。
2. **`PlayIntegrityFork` 管不到 `gmscompliance` 主进程**：`PlayIntegrityFork / PlayIntegrityFix` 默认只对 `com.google.android.gms.unstable`（Play Integrity 校验进程）伪装指纹，而弹窗的源头是 `com.google.android.gms` 主进程向 `gmscompliance-pa.googleapis.com` 发起的设备合规签入。
3. **底层真实机型与 `dev-keys` 暴露**：实测 `com.google.android.gms` 直接把系统属性里的 `HUAWEI/DBY-W09` 以及 vendor 分区带 **`dev-keys`** 的指纹（如 `qti/kona/kona:11/...:user/dev-keys`）发给了谷歌服务器，于是谷歌返回了 **`field 1 = 1`（`ENFORCE` / 未认证）** 的 Ed25519 签名凭证。所有接入 Google Play Services SDK 的 App 读取这份缓存后，都会统一弹出 `UncertifiedDeviceActivity` 拦截页。

---

## 二、方案对比：为什么不用冻结 GSF / 降级 GMS / 改全局机型？

| 方案 | 效果 | 缺点 / 副作用 |
| :--- | :--- | :--- |
| 官网注册 GSF ID | 华为新版 GMS 上大多无效 | 治标不治本，经常注册了依然弹窗 |
| 冻结 `com.google.android.gsf` | 立刻不弹窗 | 影响 FCM 后台消息推送，少数强依赖 GSF 的服务异常 |
| 降级 GMS + 禁止更新 | 临时绕过 | 新版 Gemini / Google / Play 商店直接提示需更新 GMS 而无法使用 |
| Magisk 全局 `resetprop` 改机型 | 可过认证 | 改动系统全局属性，可能导致**鸿蒙多屏协同、超级终端、平行视界、手写笔适配**及国产 App 识别异常 |
| **本方案：LSPosed 单应用局部伪装（推荐）** | **谷歌服务器直接下发真·已认证凭证（`field 1 = 2`）** | **零全局副作用**；不丢 FCM 推送；Play 商店和 GMS 可放心自动更新到最新版；随时关闭开关 100% 还原 |

---

## 三、核心原理

利用开源 LSPosed 模块 **[Hide My Device](https://github.com/imkamaran/HideMyDevice)**（MIT 协议，原生支持 LSPosed API 101/102），**仅在 `com.google.android.gms` 和 `com.android.vending` 两个进程内** Hook `android.os.Build` 以及 `android.os.SystemProperties`（**关键：它能同时接管 `ro.vendor.build.fingerprint` 等全套分区指纹属性，抹掉 `dev-keys`**），且其余所有隐私/标识字段（`Android ID`、`IMEI`、账号、定位等）全部留空不碰。

随后删除旧的 `cache.pb` 让 GMS 重新向谷歌签入，即可拿到谷歌服务器官方签发的 **`field 1 = 2`（`DO_NOT_ENFORCE` / 已认证）** 凭证，一次性解除所有谷歌登录应用的拦截，同时系统全局 `getprop` 保持 100% 原厂 `HUAWEI / DBY-W09`。

---

## 四、前置条件

1. 设备已获取 **Root**（Magisk / KernelSU / APatch）。
2. 已安装并正常运行的 **LSPosed**（推荐官方 LSPosed v2.x，API 101/102）。
3. 已安装原生 GMS（如 LiteGapps / OpenGApps 等），且网络环境可正常访问 `gmscompliance-pa.googleapis.com`。
4. 电脑已安装 `adb` 与 Python 3（用于可选的一键写入与 `cache.pb` 拆包验证；纯手机端手动操作亦可）。

---

## 五、详细操作步骤

### 第 1 步：安装 Hide My Device 模块

前往 GitHub Releases 下载并安装最新正式版 APK：

- 仓库地址：[imkamaran/HideMyDevice Releases](https://github.com/imkamaran/HideMyDevice/releases)（本文实测版本：`HideMyDevice-v1.4.0-release.apk`，包名 `io.github.imkamaran.hidemydevice`）。

### 第 2 步：写入认证机型配置（仅填 Build / Model 9 项）

> **重要**：所有与账号/设备唯一标识相关的字段（`IMEI`、`Serial`、`Android ID`、`Advertising ID`、`MediaDrm`、定位、虚拟账号等）**必须保持为空**，只填下面 9 项机型与指纹字段！

本仓库已提供适配 **Android 12（API 31）**（如鸿蒙 4.2 底层）的正版 Google Pixel 6（`oriole`）配置文件：[`profiles/pixel6-android12-ids.xml`](profiles/pixel6-android12-ids.xml)。

#### 方式 A：电脑一键写入（推荐，免手敲）

设备连接电脑并开启 USB 调试后，在仓库根目录运行：

- **Windows (PowerShell)**：
  ```powershell
  .\scripts\apply_profile.ps1
  ```
- **macOS / Linux**：
  ```bash
  chmod +x scripts/apply_profile.sh
  ./scripts/apply_profile.sh
  ```
  > 若电脑同时连了多台 ADB 设备，可加 `-Serial <设备号>`（PowerShell）或 `-s <设备号>`（Bash）。

#### 方式 B：手机/平板上手动填写

先完成第 3 步启用模块，再打开 **Hide My Device**，仅在 **Device Model** 分组中填入以下 9 项（其他所有项留空）：

| 字段 | 值（Android 12 / API 31 示例） |
| :--- | :--- |
| `brand` (Device Brand) | `google` |
| `manufacturer` (Device Manufacturer) | `Google` |
| `model` (Device Model) | `Pixel 6` |
| `device` (Device Codename) | `oriole` |
| `product` (Product Name) | `oriole` |
| `build_id` (Build ID) | `SQ1D.220205.004` |
| `build_incremental` (Build Incremental) | `8151327` |
| `security_patch` (Security Patch) | `2022-02-05` |
| `fingerprint` (Build Fingerprint) | `google/oriole/oriole:12/SQ1D.220205.004/8151327:user/release-keys` |

> **其他安卓版本适配提示**：如果你的设备底层不是 Android 12（例如 Android 11 / 13 / 14），建议将上述 9 项替换为**对应安卓大版本**的官方正版 `user/release-keys` 指纹，保证与系统真实 `SDK_INT` 一致。

### 第 3 步：在 LSPosed 中仅对谷歌服务与商店启用模块

1. 打开 **LSPosed** → **模块** → 点进 **Hide My Device** → 打开 **启用模块** 开关。
2. 点击右上角菜单勾选 **显示系统应用**。
3. **只勾选以下 2 个应用**（千万不要勾选「系统框架」或其他任何 App）：
   - **Google Play 服务**（`com.google.android.gms`）
   - **Google Play 商店**（`com.android.vending`）

### 第 4 步：同步配置到 LSPosed 远程存储

回到桌面，**打开一次 Hide My Device App** 并停留 2 秒即可。

- 如果你是用方式 A 预先写入的 `ids.xml`，首次打开时 Hide My Device 会自动将其迁移进 LSPosed API 102 的远程配置（`getRemotePreferences`），无需任何额外操作。

### 第 5 步：清理旧 `cache.pb` 并拆包验证

在电脑上运行本仓库自带的验证脚本（支持一键清缓存 + 重启 GMS / Play 商店 + 自动拆包校验）：

```bash
python scripts/verify_cache.py --refresh
```

如果只想只读查看当前状态（不做清理）：

```bash
python scripts/verify_cache.py
```

#### 验证成功的输出示例

```text
=== gmscompliance/shared/cache.pb ===
Size       : 738 bytes
Verdict    : 2 -> CERTIFIED / DO_NOT_ENFORCE (已通过 Play 保护机制认证)
Issued At  : 2026-12-29 02:20:01 CST
Expires At : 2026-12-30 03:20:01 CST
GMS        : com.google.android.gms (versionCode=264934029)
--- Reported Device Info (field 5) ---
  ro.build.fingerprint        : google/oriole/oriole:12/SQ1D.220205.004/8151327:user/release-keys
  brand                       : google
  product / model             : oriole
  device                      : oriole
  manufacturer                : Google
  model / product             : Pixel 6
  sdk_int                     : 31
  ro.vendor.build.fingerprint : google/oriole/oriole:12/SQ1D.220205.004/8151327:user/release-keys
  verifiedbootstate           : green
--- Global System Props (should remain stock) ---
  model=DBY-W09
  brand=HUAWEI
  fp=HUAWEI/DBY-W09/HWDBY:12/HUAWEIDBY-W09/104.2.0.213C00:user/release-keys
```

看到 **`Verdict : 2 -> CERTIFIED / DO_NOT_ENFORCE`** 且下方 **Global System Props 保持原厂机型**，即代表彻底成功！此时打开 Play 商店 → 头像 → 设置 → 关于，即可看到「此设备已通过认证」，Google / Gemini / YouTube / 第三方谷歌登录全部恢复正常。

---

## 六、常见问题与避坑指南

1. **装完以后可以卸载 Hide My Device 吗？**
   - **不能**。`cache.pb` 凭证有有效期（通常 1～8 天），到期后 GMS 会重新向谷歌服务器签入，必须保持 Hide My Device 安装并在 LSPosed 中启用。
2. **用银行 App / 外服游戏会检测到 Hide My Device 吗？**
   - 如果你配合了 **Hide My Applist（隐藏应用列表 / HMA）**，建议顺手把 **Hide My Device** 也加入黑名单模板，防止对 Root 敏感的软件扫描已安装模块列表。
3. **配合 `PlayIntegrityFork` 使用有什么要注意？**
   - 本方案解决的是 **`gmscompliance`（Play 保护机制认证 / `UncertifiedDeviceActivity`）**，与 `PlayIntegrityFork`（解决 Play Integrity API）互补且完全兼容。
   - 使用 Magisk + Zygisk Assistant + PlayIntegrityFork 时，**不要**把 `com.google.android.gms` 和 `com.android.vending` 加入 Magisk DenyList，且保持 `遵守排除列表 (Enforce DenyList)` 关闭。
4. **`--refresh` 后提示 `cache.pb` 没有重新生成怎么办？**
   - 确认设备代理/网络可以正常访问 `gmscompliance-pa.googleapis.com`（检查代理工具的分应用代理是否放行了 Google Play 服务与 Play 商店），手动打开一次 Play 商店或 Google App，再运行 `python scripts/verify_cache.py` 查看。
5. **华为 MatePad 11 2021（鸿蒙 4.2）额外避坑备忘**：
   - Magisk 版本务必停留在 **v27.0（27000）**，不要升级到 v28+（会卡开机）；
   - LSPosed 推荐使用**官方 LSPosed v2.2.3+** 寄生管理器，避免独立管理器 APK 报“未安装”。

---

## 七、致谢与免责声明

- 感谢开源项目：[Hide My Device (imkamaran)](https://github.com/imkamaran/HideMyDevice)、[LSPosed](https://github.com/LSPosed/LSPosed)、[PlayIntegrityFork (osm0sis)](https://github.com/osm0sis/PlayIntegrityFork)、[LiteGapps](https://litegapps.github.io/)。
- 本仓库仅提供技术研究、配置模板与调试脚本，不分发任何谷歌专有 APK 或闭源固件。请自行备份重要数据并承担刷机与 Root 风险。
- License: [MIT](LICENSE)
