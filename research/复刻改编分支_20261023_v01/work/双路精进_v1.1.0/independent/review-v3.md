# v3 独立复核（限继承修复）

- 两项v2独立反例均已拒绝：漏整个父事件报REMAKE_PARENT_EVENT_DESTINATION_MISSING，错用script units报REMAKE_ADOPTED_SCRIPT_UNIT_CHANGED。
- 本次4项原生定向控制已实跑通过：全父事件去向、新ID递归继承、禁止重配/删采用unit、已接受合法删除/合并/替换。
- 总控2项补丁测试实跑通过：script/source_map必须提交；prompts必须绑定已接受script源表。
- 已在独立初判后阅读root-v3-initial，主方案与修补方向一致。

暂不放行：同一script-unit保护仍有可选stage绕过。accepted script map保持与analysis同事件ID，省略stage并将所有unit_ids改为未被使用的另一unit，双parent引用均有效，check errors=[]。总控只核role路径/hash，不核被接受文件真实stage；兼容仅在parent.stage == script时启用unit保护。

证据：probe-stage-v3.py / probe-stage-result-v3.json；这属于当前继承修复的直接绕过，未扩展泛审。建议在analysis/script提交与最终父表强绑时核协议/project/真实stage，兼容拒父表缺失/未知stage。

未检查真实媒体/UI/网络，不复查外部已更新r7；本次仍固定用户采用r6快照。
