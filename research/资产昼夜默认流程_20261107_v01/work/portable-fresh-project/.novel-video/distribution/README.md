# 小说直出视频工作流 1.0.2

给同样使用 Codex 的接收者：本包包含总控、提示词、两套资产入口、剧梦操作、字幕、FFmpeg、Ego 和 Dreama 指引，以及必要共享规则和安装工具。无需作者个人规则库。当前验证目标为 Windows 本地 Codex；脚本使用 Python 3.10+，其他系统须按其实际工具验证。

1. 解压到自己的目录，在包根运行 `安装.cmd -Project "自己的项目工作目录"`，或让 Codex 先读本说明及 `docs/安装与运行.md` 后执行。
2. 打开项目 `novel-video.config.json`，填写本机工具与资料位置。程序、平台账号、登录状态、模型权限、额度及音效素材由接收者准备；参考图库与经验文件可选。
3. 在 Codex 打开安装后的项目，开启新会话，先调用 `$novel-video-workflow-setup`，检查实际发现的技能入口。再运行 `doctor` 和 `self-test`；检查未就绪项。
4. 从 `$drama-novel-video-controller` 提交完整小说和项目设置，先初始化总控，再落盘资产和提示词。初始化前的准备记录放 `.novel-video/preflight/`，保持制作 `work` 和 `outputs` 为空。总控会优先给出主配角设定、需要用户提供的图片状态及正式命名，再按授权接续制作。

安装只操作所选项目的 `.agents/skills`、项目入口与 `.novel-video` 管理目录，不覆盖接收者全局 Codex 配置或其他同名技能。配置和原始项目资料由接收者保管。升级使用新包的 `update --project ...`；保护本地修改，替换前归档旧管理版，禁止自动回退废案。

相关技能和共享规则更新时，维护方必须同步专业维护源、正式启用副本、完整包源与新分享 ZIP，核衔接后更新最新发布入口；旧 ZIP 及被替换附件归档。接收方需取得新版后执行升级，文件包不跨电脑自行更新。

- [安装与运行](docs/安装与运行.md)：工具依赖、配置与命令。
- [更新与恢复](docs/更新与恢复.md)：正式同步、冲突处理与安全续接。
- [验证与验收](docs/验证与验收.md)：本地检查与实际制作的证据边界。
- [核心规则](../../.agents/skills/novel-video-workflow-setup/references/core.md)、[检查](../../.agents/skills/novel-video-workflow-setup/references/checks.md)、[升级规则](../../.agents/skills/novel-video-workflow-setup/references/update.md)。

本包也带 `plugin.json` 供支持本地插件的 Codex 客户端集成。默认使用上面的项目安装方式；不要同时启用同名的项目技能和插件缓存副本。插件加载、账号连接和真实生产必须在接收者当前客户端实际核验。

安装校验、离线合成测试、平台保存、实际看听和用户接受分别判断。完整小说生产仍需要项目输入、主配角图片及有效授权；本包不自带平台服务，不自动消费预算，不承诺生成画面完全一致。
