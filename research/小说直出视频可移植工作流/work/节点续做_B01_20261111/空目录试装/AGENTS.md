<!-- novel-video-workflow:begin -->
本项目使用小说／剧本／原片统一视频工作流。开始、恢复和阶段交接时：
1. 读取 `.agents/skills/novel-video-workflow-setup/SKILL.md`，再读其 `references/core.md`；按实际阶段读取专业技能及 checks.md / update.md。
2. 读取项目 `novel-video.config.json` 与当前项目记录；运行该技能 `scripts/workflow.py doctor --project .`，核当前实际入口，不能借安装通过宣称平台或媒体通过。
3. 先按 setup 的 `references/intake.md` 核来源、目标终点、材料、本地化选择和卡点；已有决定不重问。完整找源仍缺卡点才问，明确前不进行资产或提示词创作。新制作从 `$drama-novel-video-controller` 开始；小说不强制经过剧本技能，已有受管项目按状态续做。
4. 保留使用者现有授权、暂停及项目事实；旧版废案不进入默认读取，不读取作者个人规则库。
5. 调用专业脚本使用该技能 `scripts/workflow.py run --project . --skill <技能名> -- <脚本相对路径> <参数>`；所选终点和实际授权共同约束执行，完成后停止，不默认 BGM 或发布。
<!-- novel-video-workflow:end -->
