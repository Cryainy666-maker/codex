# r4唯一改拍受影响复核

EP02-S01-B005补入的可发声衔接已复核通过；两Word同源映射通过。当前正式delivery仍为FAIL，原生Word重开和真实页面渲染/逐页看审保持pending，不扩大为完整创作或交付通过。

## 最小变化核实

读取root-project/work/script-r3-frozen.json与当前work/script.json后按集、场、beat逐值diff，恰好只有EP02-S01第5拍不同；其他11拍、集/场元数据完全相同。cast.json与r3已冻结SHA相同。新拍仍type=vo、speaker=ines，没有改人设、事件范围或其他语义选择。

当前西语明确串起：Clara取出之前隐藏的信 → 第一人称叙述者大声读出 → 信证实父亲将戒指留给她 → 所有人听见。中文相应为“克拉拉终于拿出她藏起的信。我当众读出，信里证实，父亲把戒指留给了我。所有人都听清了。”两语执行者、先后、信件与戒指的因果、公开知情结果一致，接住B004要求拿信，并衔接B006收回戒指、信留众人面前。该合成样稿的局部可听因果缺口已补足；未进行真实录音听审。

独立解包两份r4实际DOCX，定位EP02_EP02_S01_B005完整书签段落：制作版为Inés Valdés (VO)，审阅版为伊内斯·巴尔德斯-Inés Valdés（VO），正文与中文译文均等于当前同源值。

## 独立真实检查

- 实跑check_word_pair只读CLI：STRUCTURE_PASS，fresh输出与当前work/pair-r4.json完整相同；整对文件仍为2集、2场、12beat的当前映射，没有仅看改拍而跳过实际双Word合同。
- 实跑adaptation_workflow check --stage delivery：退出1、FAIL，继续报document_review缺有效记录路径与delivery/final_check缺失。拒绝合理。
- r4两份实际renderer日志均仍为“LibreOffice soffice.exe was not found on PATH”。没有原生重开和真实页图证据，未把错误改判为通过。
- 本次七个输入对象（含r3冻结源）检查前后SHA完全一致，搭档仅写partner。没有重跑已核A/B/D全套，不改当前skill/维护源/安装、不打包。

原始CLI输入/回包：partner/r4-pair-cli.json、r4-delivery-cli.json；diff、改拍两Word实际段落、输入SHA及只读校验：partner/r4-object-inspection.json。复核入口partner/inspect_r4.py。

当前对象SHA：script c04501205a672a8509de6213c2e9e324d2f3c69eaefcd3e5619b9661474e8465；production-r4.docx 04c68d06e0a3d69979cd51f9d10063fcfb6d2433e553a3b38e669655928e656c；review-r4.docx 735d55343beb688ddbcd342c9a34a5e15560894fedda207f782339863a73eeee；pair-r4.json e71442cde8faa9f16861fdbe52846961ace1275de35fc6c3ae52522fd09bc3da。

这是本轮合成样稿的一拍修复，未发现需要更改v1.1.24技能规则的缺陷。r3独立初判与讨论保持原字节，r4以本补充记录覆盖受影响对象；原生/页面、完整创作语义和真实业务验收边界不变。
