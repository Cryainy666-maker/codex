# 候选 v2 独立行为核验

冻结输入candidate-v2.json；在独立副本测试。

## 已确认修复
原v1七类反例均不再全绿：跨事件源位置逆序/重复、NaN/Infinity、源video缺sha、伪父事件、空decision在bind拒绝；未观察慢动作/移焦在check拒绝。带sha嵌套证据实字节变更继续使global/local snapshot变化且check报错。

17项定向测试全通过，含合法同一真实源镜连续不重叠continue分片，以及单HTML/实图/小剧本原生导出verify。

## 当前不放行的剩余结构问题
- 父表中完整源事件及源镜可在子表彻底消失，无删除/合并/替换去向；全check errors=[]。仅核被选source_event_ids的镜头覆盖，未核全父表事件去向。
- script父表event.unit_ids与子表当前事件unit_ids矛盾仍errors=[]，未落实采用稿单元的稳定继承。
- 总控script阶段source_map尚未列REQUIRED，validate_prompt_parent_maps对不存在source_map deliverables循环空列表，可跳过script阶段映射。

证据probe-lineage-v2.py和probe-lineage-results-v2.json。应保合法改编的删除/合并/替换，但必须显式说明去向；不可用机械强保所有源事件代替真实改编。

限制同v1；未检查真实媒体、平台或用户验收。
