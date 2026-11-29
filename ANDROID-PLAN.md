# CL 创造启动器 — 安卓移植评估（D1）

> 评估时间：2026-11-29
> 结论：**技术上可行，UI 层需要重写，工作量约 3-6 周（业余时间）**

## 一、现有代码可复用度

| 模块 | 能否直接复用 | 说明 |
|---|---|---|
| `launcher.py` | ✅ 80% | 版本解析、classpath、离线 UUID 全是纯 Python |
| `downloader.py` | ✅ 90% | 只依赖 urllib |
| `fastdl.py` | ✅ 95% | 多线程下载，安卓可用 |
| `loaders.py` | ✅ 85% | Fabric/Quilt/Forge 安装逻辑通用 |
| `server.py` | ⚠️ 40% | 开服在手机上不现实（内存/性能），建议砍掉 |
| `auth_ms.py` | ✅ 90% | 微软登录流程通用，但要换成系统浏览器 |
| `modsrc/modpack/translate` | ✅ 95% | 纯网络模块 |
| `boardsrc/board_account` | ✅ 95% | 纯网络模块 |
| `platform_paths.py` | ✅ 已预留 | 当初就是为安卓分平台写的 |
| `ui.py`（约 5000 行）| ❌ 0% | tkinter 在安卓不可用，必须重写 |
| `crop_dialog/login_window/browser_window` | ❌ 0% | 都是 tkinter/pywebview |

**核心逻辑复用率：约 70%**
**UI 层：必须用 Kivy 重写**

## 二、技术选型

| 方案 | 优点 | 缺点 | 建议 |
|---|---|---|---|
| **Kivy + Buildozer** | 纯 Python，生态成熟 | 界面风格偏移动端，需要重新设计 | ✅ 推荐 |
| BeeWare/Toga | 原生控件 | 安卓支持还不完善 | ❌ |
| 改 Web（Flask + WebView）| 复用现有 HTML 知识 | 性能差，文件操作受限 | ❌ |
| Flutter + Python 后端 | 性能好 | 要写两份代码 | ⚠️ 工作量大 |

## 三、安卓端必须解决的硬问题

### 1. Java 运行时（最关键）
```
安卓上要跑 Minecraft Java 版，必须有 Java
方案：集成 PojavLauncher 用的 JRE 打包（aarch64 JRE 8/17）
体积：约 40-80 MB
```
参考：PojavLauncher 用的是 `openjdk-17-aarch64` 和 LWJGL 的 Android 移植版。

### 2. LWJGL / OpenGL
```
PC 版 Minecraft 用 LWJGL 3 + OpenGL
安卓需要：LWJGL 的 Android 移植（Pojav 提供）
        + 适配 GL4ES / VirGL
```
**这部分不能自己写，必须复用 PojavLauncher 的开源实现（GPL 协议，注意授权）**。

### 3. 文件系统
```
安卓 11+ 分区存储限制
需要：SAF（存储访问框架）或 MANAGE_EXTERNAL_STORAGE 权限
游戏目录建议放 /Android/data/<包名>/files/.minecraft
```

### 4. 输入
```
触屏操作需要虚拟摇杆 + 按钮映射层（Pojav 有现成方案）
```

## 四、分阶段计划

### 阶段 1（1 周）：骨架跑通
- [ ] Kivy 项目结构
- [ ] 版本列表 / 启动按钮（只做离线）
- [ ] 用 Buildozer 打出 APK
- [ ] **验证：能启动 Minecraft 到主菜单**

### 阶段 2（1-2 周）：核心功能
- [ ] 版本下载（复用 downloader/fastdl）
- [ ] 加载器安装（Fabric 优先）
- [ ] 账号（离线 + 微软登录用系统浏览器）
- [ ] 模组管理

### 阶段 3（1-2 周）：体验完善
- [ ] 触屏控制层
- [ ] 下载页 / 推荐
- [ ] 设置（内存、JVM 参数）
- [ ] 中文界面打磨

### 阶段 4（可选）
- [ ] 在线讨论
- [ ] 光影包管理
- [ ] 开服（基本不现实，建议不做）

## 五、现实建议

```
① 安卓 8GB 内存手机跑 Java 版，帧数通常 20-40，体验一般
② 开服功能建议直接砍掉（手机扛不住）
③ 皮肤/披风上传可以保留
④ 最省力的路径：基于 PojavLauncher 二次开发
   —— 它已经解决了 JRE + LWJGL + 触控三大难题
   —— 但它是 GPLv3，二次开发必须开源
```

## 六、如果要做，第一步做什么

```
1. 先在一台安卓机上装 PojavLauncher，确认能跑起来
2. 如果 Pojav 都跑不动 → 你这台手机不适合，别做了
3. 如果能跑 → 我可以帮你写 Kivy 版 UI，复用现有下载/安装逻辑
```

**需要我先做阶段 1 的骨架吗？**（大概需要你在手机上装 Buildozer 环境，或者用 GitHub Actions 云打包）
