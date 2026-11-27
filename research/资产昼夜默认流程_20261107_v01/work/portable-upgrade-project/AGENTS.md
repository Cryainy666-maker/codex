<!-- novel-video-workflow:begin -->
本项目使用小说直出视频工作流。开始、恢复和阶段交接时：
1. 读取 `.agents/skills/novel-video-workflow-setup/SKILL.md`，再读其 `references/core.md`；按实际阶段读取专业技能及 checks.md / update.md。
2. 读取项目 `novel-video.config.json` 与当前项目记录；运行该技能 `scripts/workflow.py doctor --project .`，核当前实际入口，不能借安装通过宣称平台或媒体通过。
3. 调用专业脚本使用该技能 `scripts/workflow.py run --project . --skill <技能名> -- <脚本相对路径> <参数>`，传入本机配置。小说生产从 `$drama-novel-video-controller` 开始，不运行剧本技能。
4. 保留使用者现有授权、暂停及项目事实；旧版废案不进入默认读取，不读取作者个人规则库。
<!-- novel-video-workflow:end -->
