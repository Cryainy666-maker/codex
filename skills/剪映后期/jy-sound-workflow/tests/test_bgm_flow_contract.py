"""Directory-local guards for the BGM documentation contract, not a media validator.

Only the three named current Markdown files are read. Mutation checks alter
strings in memory and prove that documented regressions are detected.
These tests do not execute natural-language instructions or certify a timeline.
"""
from pathlib import Path
import unittest


BASE = Path(__file__).resolve().parents[1]


def section(text, heading, level=2):
    prefix = '#' * level + ' '
    start = text.index(prefix + heading + '\n') + len(prefix + heading + '\n')
    return text[start:].split('\n' + prefix, 1)[0]


def stage_contract(skill, execution):
    scope = section(skill, '草稿声音制作：范围与来源')
    sequence = section(skill, '草稿声音制作：固定执行顺序')
    interface = section(execution, '适用阶段与候选含义')
    assert '仅在进入声音编译、草稿写入及保存回读阶段适用' in scope
    assert '不要求时间线GUID' in scope and '不调用编译器' in scope
    assert '不为满足本节自动读取目录外规则' in scope
    assert '不能降低制作检查要求' in scope
    assert '## 先核范围与来源\n' not in skill
    assert '## 固定执行顺序\n' not in skill
    assert '“编译候选”' in sequence and '“BGM候选包”' in sequence
    assert '不能互代' in sequence
    assert '不属于此处编译候选' in sequence
    assert '不是BGM候选研究的前置条件' in interface
    assert '不能直接作为提交依据' in interface


def timing_contract(reference):
    checks = section(reference, '交付检查')
    timed = section(checks, '有数值时码的区间', 3)
    unknown = section(checks, '未知时长的顺序区间', 3)
    partial = section(checks, '部分已知与非法时码', 3)
    report = section(checks, '来源与结果报告', 3)
    assert '按每集、每种时基及各区间' in checks
    assert '起止均为有限数值时检查' in timed
    assert '非负起点、正长度' in timed and '连续性和无重叠' in timed
    assert '不能跨时基或跨集' in timed and '显式留白也参与覆盖检查' in timed
    assert 'start_s/end_s均为null' in unknown
    assert '段落顺序、集段覆盖、入退触发点' in unknown
    assert 'NOT_APPLICABLE_UNKNOWN_DURATION' in unknown
    assert '不判为数值通过' in unknown and '不因合法null判失败' in unknown
    assert '其他已知区间照常检查' in partial
    assert '不证明跨越未知部分的数值连续性' in partial
    for invalid in ('单边null', '缺少必填字段', '字符串/布尔值', 'NaN/Infinity',
                    '负起点', '零长或倒序'):
        assert invalid in partial
    assert '不能伪装成合法未知时长而跳过检查' in partial
    assert '不能笼统声称' in report
    assert '区间正长度/连续性/无重叠与有据边界' not in checks


def candidate_source_contract(skill, reference):
    research = section(skill, '收到剧本和提示词：默认交付BGM候选包')
    steps = section(reference, '分析与选曲顺序')
    assert '直接在Artlist官网检索' in research
    assert '不再等待通用库出现缺口' in research
    assert '每种实际所需情绪10首、全部来自Artlist' in research
    assert '仅在允许读取时辅助排重、来源/版本核对' in research
    assert '直接到Artlist官网' in steps
    assert '旧库足够也不免除本轮官网实查' in steps
    assert '整包范围按作品/单曲身份去重，不跨池重复' in steps
    assert '用户库 N/10' in steps and 'Artlist N/10' in steps
    assert '用户已指定音频库并要求在库内选时' in reference
    assert '只在该库内筛选' in reference
    assert '不要求官网实查、不自动补外站' in reference
    assert 'source_policy: user_library' in research


def precision_contract(reference):
    precision = section(reference, '精准检索：少标签，先核音乐作用', 3)
    assert '一个核心情绪，必要时加一个辅助标签' in precision
    assert '禁止把多种情绪全部AND' in precision
    assert '或全部OR再按命中数量排名' in precision
    assert '对峙池不能仅凭Sad/悲伤准入' in precision
    assert 'Serious/严肃单独出现也不足' in precision
    assert '只列“待核”，不计入已匹配数量' in precision
    assert '用户初选仍完整保留在独立初选区' in precision
    assert '不能只缩短标签展示而保留已发现不适配的曲目' in precision
    template = section(reference, 'HTML固定输出模板')
    assert '主表默认显示“核心情绪”1项' in template
    assert '完整官网情绪/乐器的中文译文与原始值' in template
    assert '官网完整信息' in template


def local_library_scope_contract(skill, execution):
    scope=section(skill,'草稿声音制作：范围与来源')
    assert '3. 涉及音效/短音乐选材时，按上文确定的来源选材' in scope
    assert '指定剪映站内音效时直接在站内选' in execution
    assert '仅调整已有BGM的音量、淡化或续接时，不询问或扫描音效库' in scope
    assert '仅粗剪、字幕、BGM候选或仅调整已有BGM不询问或扫描库' in execution


class BgmFlowContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skill = (BASE / 'SKILL.md').read_text(encoding='utf-8-sig')
        cls.execution = (BASE / 'references/execution.md').read_text(encoding='utf-8-sig')
        cls.reference = (BASE / 'references/bgm-candidate-package.md').read_text(encoding='utf-8-sig')

    def test_research_and_production_stage_contract(self):
        stage_contract(self.skill, self.execution)

    def test_existing_bgm_controls_do_not_require_local_sfx_library(self):
        local_library_scope_contract(self.skill,self.execution)

    def test_unconditional_local_inventory_regression_is_detected(self):
        anchor='3. 涉及音效/短音乐选材时，按上文确定的来源选材'
        self.assertEqual(self.skill.count(anchor),1)
        bad=self.skill.replace(anchor,'3. 先完成本批本地库盘点/识别')
        with self.assertRaises(AssertionError):
            local_library_scope_contract(bad,self.execution)
        local_library_scope_contract(self.skill,self.execution)

    def test_research_recommendations_do_not_finalize_selection(self):
        scope = section(self.skill, '草稿声音制作：范围与来源')
        self.assertIn('候选研究中的主备曲是建议，不等于用户已定曲', scope)
        self.assertIn('已有本批自主选曲授权直接沿用', scope)

    def test_timing_applicability_contract(self):
        timing_contract(self.reference)

    def test_estimate_is_not_source_or_locked_edit(self):
        timed = section(self.reference, '有数值时码的区间', 3)
        self.assertIn('estimated只在独立的估算时基内核算', timed)
        self.assertIn('不能作为source或locked_edit的已核结果', timed)

    def test_unknown_duration_is_not_zero_or_a_fabricated_duration(self):
        unknown = section(self.reference, '未知时长的顺序区间', 3)
        self.assertIn('不把0当未知', unknown)
        self.assertIn('不编造时长以通过检查', unknown)

    def test_reintroduced_unscoped_stage_is_detected(self):
        anchor = '仅在进入声音编译、草稿写入及保存回读阶段适用'
        self.assertEqual(self.skill.count(anchor), 1)
        bad = self.skill.replace(anchor, '对所有研究和制作任务均适用')
        with self.assertRaises(AssertionError):
            stage_contract(bad, self.execution)
        stage_contract(self.skill, self.execution)

    def test_reintroduced_unconditional_numeric_check_is_detected(self):
        anchor = 'NOT_APPLICABLE_UNKNOWN_DURATION'
        self.assertEqual(self.reference.count(anchor), 1)
        bad = self.reference.replace(anchor, 'FAILED_NULL_TIME')
        with self.assertRaises(AssertionError):
            timing_contract(bad)
        timing_contract(self.reference)

    def test_unknown_cannot_exempt_other_known_timebases(self):
        anchor = '其他已知区间照常检查'
        self.assertEqual(self.reference.count(anchor), 1)
        bad = self.reference.replace(anchor, '其他已知区间也一并免检')
        with self.assertRaises(AssertionError):
            timing_contract(bad)
        timing_contract(self.reference)

    def test_official_search_and_project_snapshot_are_required(self):
        research = section(self.skill, '收到剧本和提示词：默认交付BGM候选包')
        self.assertIn('02_自建执行技能/bgm-emotion-library/SKILL.md', research)
        candidate_source_contract(self.skill, self.reference)
        self.assertIn('library.json SHA', research)
        self.assertIn('限定单包时不扩读通用库', research)
        self.assertIn('不得将任何剧的集数、人物、对白或秒点写成通用默认答案', research)

    def test_library_auxiliary_role_and_single_package_limit_are_explicit(self):
        steps = section(self.reference, '分析与选曲顺序')
        self.assertIn('仅辅助排重和来源/版本核对', steps)
        self.assertIn('无访问权限时明确限制', steps)
        self.assertIn('不自动读旧技能或历史项目绕过', steps)

    def test_reintroduced_library_first_policy_is_detected(self):
        candidate_source_contract(self.skill, self.reference)
        mutations = (
            ('skill', '直接在Artlist官网检索',
             '优先查询旧库，只有缺口才在Artlist与KindleMusic Essential检索'),
            ('reference', '旧库足够也不免除本轮官网实查',
             '旧库足够则免除本轮官网实查，只有存在缺口时补曲'),
        )
        for target, anchor, replacement in mutations:
            with self.subTest(target=target):
                original = self.skill if target == 'skill' else self.reference
                self.assertEqual(original.count(anchor), 1)
                bad = original.replace(anchor, replacement)
                with self.assertRaises(AssertionError):
                    candidate_source_contract(bad if target == 'skill' else self.skill,
                                              bad if target == 'reference' else self.reference)
        candidate_source_contract(self.skill, self.reference)

    def test_library_sufficient_does_not_waive_project_analysis(self):
        delivery = section(self.reference, '最低交付')
        self.assertIn('使用已有通用库不免除本批逐段分析和候选包交付', delivery)
        self.assertIn('不随库更新自动重绑', delivery)

    def test_precision_search_and_compact_template_contract(self):
        precision_contract(self.reference)

    def test_sad_only_admission_or_bulk_emotion_query_is_detected(self):
        mutations = (
            ('对峙池不能仅凭Sad/悲伤准入', '对峙池可以仅凭Sad/悲伤准入'),
            ('禁止把多种情绪全部AND', '建议把多种情绪全部AND'),
            ('Serious/严肃单独出现也不足', 'Serious/严肃单独出现即可通过'),
        )
        for before, after in mutations:
            with self.subTest(before=before), self.assertRaises(AssertionError):
                precision_contract(self.reference.replace(before, after))
        precision_contract(self.reference)

    def test_cosmetic_only_reselection_or_dropped_source_is_detected(self):
        mutations = (
            ('不能只缩短标签展示而保留已发现不适配的曲目', '只缩短标签展示即可完成重选'),
            ('用户初选仍完整保留在独立初选区', '可以删除用户初选'),
            ('完整官网情绪/乐器的中文译文与原始值', '只保留核心标签'),
        )
        for before, after in mutations:
            with self.subTest(before=before), self.assertRaises(AssertionError):
                precision_contract(self.reference.replace(before, after))
        precision_contract(self.reference)


if __name__ == '__main__':
    unittest.main(verbosity=2)
