"""Check declared localization configuration and explicit conflicts, never media quality."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def document_findings(text, role="prompt"):
    if role in ("source", "source_quote", "reference", "history"):
        return [], []
    errors, warnings = [], []
    # Scan explicit language targets themselves; an extra "language/voice" keyword
    # must not be required for "Use only Castilian Spanish" to be recognized.
    lexis=r'(?:vocabulary|expressions?|wording|usage|variants?)'
    es_lexis=r'(?:vocabulario|expresiones?|variantes?|usos?)'
    spain=r"西班牙(?:本土)?(?:西班牙语|西语|口音|用语|表达|词汇|方言|语言)|\b(?:castilian spanish|peninsular spanish|european spanish|iberian spanish|(?:castilian|peninsular|european|iberian)(?: spanish)? "+lexis+r"|spanish (?:from|of|for) spain|(?:espanol|castellano) (?:de espana|peninsular|europeo|iberico|hablado en espana)|"+es_lexis+r" (?:de espana|peninsular(?:es)?)|spain[- ]only(?: spanish)?(?: accent)?)\b"
    latam=r"拉美(?:西班牙语|西语|口音|用语|表达|词汇|方言|语言)|\b(?:latin[ -]american (?:spanish|accents?|"+lexis+r")|spanish for latin america|latin[- ]only(?: spanish)?|latin[ -]america-only(?: spanish)?|espanol (?:latinoamericano|de (?:latinoamerica|america latina))|"+es_lexis+r" (?:latinoamerican[oa]s?|de (?:latinoamerica|america latina))|acento(?:s)? latinoamericano(?:s)?)\b"
    # Geographic labels identify declared single-country language targets, not
    # certified dialects, a character's nationality, or research/adoption facts.
    latin_country_names=r'mexico|colombia|peru|argentina|chile|costa rica|brazil|brasil|cuba|dominican republic|republica dominicana|puerto rico|uruguay|paraguay|bolivia|ecuador|venezuela|guatemala|honduras|el salvador|nicaragua|panama'
    latin_country_adjectives=r'mexican|colombian|peruvian|argentine|argentinian|chilean|costa rican|brazilian|cuban|dominican|puerto rican|uruguayan|paraguayan|bolivian|ecuadorian|venezuelan|guatemalan|honduran|salvadoran|nicaraguan|panamanian'
    latin_country_cn=r'墨西哥|哥伦比亚|秘鲁|阿根廷|智利|哥斯达黎加|巴西|古巴|多米尼加|波多黎各|乌拉圭|巴拉圭|玻利维亚|厄瓜多尔|委内瑞拉|危地马拉|洪都拉斯|萨尔瓦多|尼加拉瓜|巴拿马'
    country_names=latin_country_names+r'|united states|estados unidos|usa|equatorial guinea|guinea ecuatorial'
    country_adjectives=latin_country_adjectives+r'|equatoguinean'
    country_cn=latin_country_cn+r'|美国|赤道几内亚'
    country_es_adjectives=r'mexicano|colombiano|peruano|argentino|chileno|costarricense|brasileno|cubano|dominicano|puertorriqueno|uruguayo|paraguayo|boliviano|ecuatoriano|venezolano|guatemalteco|hondureno|salvadoreno|nicaraguense|panameno|estadounidense|ecuatoguineano'
    country_targets=r'\b(?:(?:'+country_adjectives+r') spanish|spanish (?:(?:from|of|for) |spoken in )(?:'+country_names+r')|(?:espanol|castellano) (?:(?:de |hablado en )(?:'+country_names+r')|'+country_es_adjectives+r'))\b|(?:'+country_cn+r')(?:本土)?(?:西班牙语|西语|口音|用语|表达|词汇|方言)'
    def variety_targets(places, adjectives, es_adjectives):
        # Match the complete language noun phrase, so its governing use/adopt
        # verb still owns negation. A country/story label alone is no target.
        en_noun=r'(?:dialect|variety|accent)'
        es_noun=r'(?:dialecto|variedad|acento)'
        idioma=r'(?:espanol|castellano)'
        return (r'\b(?:'
            r'(?:spanish\s+(?:(?:in|with)\s+(?:the\s+)?)?'+en_noun+r'|'+en_noun+r'\s+of\s+spanish)\s+(?:(?:only|exclusively|solely)\s+)?(?:of|from|spoken in)\s+(?:'+places+r')'
            r'|(?:'+adjectives+r')\s+'+en_noun+r'\s+of\s+spanish'
            r'|(?:'+places+r")[\x27’]s\s+"+en_noun+r'\s+of\s+spanish'
            r'|spanish\s+(?:as\s+)?spoken\s+in\s+(?:'+places+r')'
            r'|'+es_noun+r'\s+(?:(?:de|del)\s+)?'+idioma+r'\s+(?:de|hablado en)\s+(?:'+places+r')'
            r'|'+idioma+r'\s+(?:en|con)\s+(?:(?:el|la)\s+)?'+es_noun+r'\s+de\s+(?:'+places+r')'
            r'|'+es_noun+r'\s+(?:'+es_adjectives+r')\s+(?:(?:de|del)\s+)?'+idioma+
            r'|'+es_noun+r'\s+(?:(?:de|del)\s+)?'+idioma+r'\s+(?:'+es_adjectives+r'))\b')
    spain+='|'+variety_targets(r'spain|espana',r'castilian|peninsular|european|iberian',r'peninsular|europe[oa]|iberic[oa]|castellan[oa]')
    latam+='|'+variety_targets(r'latin america|latinoamerica|america latina',r'latin[ -]american',r'latinoamerican[oa]')
    country_targets+='|'+variety_targets(country_names,country_adjectives,country_es_adjectives)
    regional=spain+'|'+latam+'|'+country_targets
    exclusive=r"仅(?:仅|限|用|面向)?|只(?:能|限|用|采用|使用|面向)?|\b(?:only|alone|exclusively|solely|solo|solamente|exclusivamente|unicamente)\b"
    negative=r"(?:(?:避免|不再|不得|不要|不能|禁止|不)(?:再|仅仅|仅|只)?(?:采用|使用|模仿|生成|要求|限定为|限定|排除|用|面向|针对|服务|为)?(?:仅仅|仅|只)?|(?:do not|don't|never|avoid|must not|should not|not)\s+(?:(?:only|exclusively|solely|just)\s+)?(?:use|adopt|imitate|generate|require|target|speak|write|exclude|excluding)(?:\s+(?:only|exclusively|solely|just|in|for|the|a|an|any|spanish|language))*|no\s+(?:usar|uses|utilizar|utilices|adoptar|generar|imitar|excluir|excluyas|excluya|excluyan)(?:\s+(?:solo|solamente|exclusivamente|unicamente|el|la|los|las|un|una|en|para|espanol|de))*|evitar|evita)\s*$"
    negative+=r"|\b(?:do not|don't|never|must not|should not)\s+use\s+all(?:\s+of)?(?:\s+the)?\s*$"
    exclusion=r"(?:不带|不得带|禁止|不要)(?:任何)?拉美口音|\b(?:do not use|don't use|without|no)\s+(?:any\s+)?latin[ -]american(?: spanish)? accents?\b|\b(?:exclude|excluding)\s+(?:any\s+)?(?:spanish from spain|spain|latin american spanish|latin america)\b|\b(?:sin|no (?:usar|uses|utilizar|utilices))\s+acento(?:s)? latinoamericano(?:s)?\b|排除(?:西班牙|拉美)(?:用法|口音|西语|读者|受众)|\bexclu(?:ye|ir|yendo)\s+(?:el\s+)?(?:espanol de espana|espana|latinoamerica)\b"
    # Excluding a region's words/variants is an explicit regional target even
    # when the text never names a dialect or accent.
    exclusion+=r'|排除(?:西班牙|拉美)(?:用语|表达|词汇|方言|变体|语言)'
    exclusion+=r'|\b(?:do not use|don\x27t use|without|no|exclude|excluding)\s+(?:any\s+)?(?:latin[ -]american|castilian|peninsular|european)(?: spanish)?\s+'+lexis+r'\b'
    exclusion+=r'|\b(?:sin|no (?:usar|uses|utilizar|utilices)|exclu(?:ye|ir|yendo|yas|ya|yan))\s+(?:(?:el|las|los)\s+)?'+es_lexis+r'\s+(?:latinoamerican[oa]s?|peninsular(?:es)?|de (?:espana|latinoamerica|america latina))\b'
    # Universal quantifiers still exclude the entire regional lexicon. Match
    # vocabulary/variants, not the removal of one individual quoted word.
    exclusion+=r'|\b(?:exclude|excluding)\s+(?:all(?:\s+of)?(?:\s+the)?|any)\s+(?:latin[ -]american|castilian|peninsular|european)(?: spanish)?\s+'+lexis+r'\b'
    exclusion+=r'|\b(?:exclu(?:ye|ir|yendo|yas|ya|yan)|sin)\s+tod[oa]s?\s+(?:(?:el|la|las|los)\s+)?'+es_lexis+r'\s+(?:latinoamerican[oa]s?|peninsular(?:es)?|de (?:espana|latinoamerica|america latina))\b'
    exclusion+=r'|排除(?:全部|所有|一切)(?:西班牙|拉美)(?:用语|表达|词汇|方言|变体|语言)'
    exclusion+=r'|\bexclu(?:ye|ir|yendo|yas|ya|yan)\s+(?:el\s+)?(?:vocabulario|expresiones|variantes|usos)\s+usad[oa]s?\s+en\s+(?:espana|latinoamerica|america latina)\b'
    # Whole-category prohibitions are equivalent to excluding that regional
    # lexicon. Words/terms belong only to this quantified branch: editing a
    # single regional word is not a regional language exclusion.
    universal_lexis=r'(?:vocabulary|expressions?|wording|usage|variants?|words?|terms?|lexicon)'
    universal_quant=r'(?:(?:the\s+)?entire|all(?:\s+of)?(?:\s+the)?|any|every(?:\s+single)?|each\s+and\s+every)'
    exclusion+=r'|\b(?:ban|banning|prohibit|prohibiting|forbid|forbidding|disallow|disallowing|exclude|excluding|remove|removing|delete|deleting)\s+'+universal_quant+r'\s+(?:latin[ -]american|castilian|peninsular|european)(?: spanish)?\s+'+universal_lexis+r'\b'
    exclusion+=r'|\b(?:prohibir|prohibe|prohibas|prohiban|vetar|veta|excluir|excluye|excluyas|eliminar|elimina|elimines)\s+tod[oa]s?\s+(?:(?:el|la|las|los)\s+)?(?:vocabulario|expresiones?|variantes?|usos?|palabras?|terminos?)\s+(?:latinoamerican[oa]s?|peninsular(?:es)?|de (?:espana|latinoamerica|america latina))\b'
    exclusion+=r'|(?:禁止|禁用|删除|删去)(?:全部|所有|一切)(?:西班牙|拉美)(?:用语|表达|词汇|方言|变体|语言)'
    negated_exclusion=r"(?:\b(?:do not|don't|never|must not|should not|avoid|no)|不要|不得|禁止)\s*$"
    historic=r"旧口径|旧目标|旧要求|旧稿原句|旧提示词|历史(?:引述|引用|引句|引文|原文|要求|口径)?|来源原句|来源(?:文本|材料|文件|原文)(?:中)?(?:写道|说|提到|指出|要求|记载)|引用|曾经|\b(?:previous|historical|formerly|quoted|source quot(?:e|ation)|source (?:text|document) (?:says?|said|states?|stated|reads?|read)|old (?:target|requirement|prompt))\b|(?:texto|documento) (?:fuente|original) (?:dice|decia|indica)|cita historica|objetivo anterior|anteriormente"
    historic+=r'|来源(?:文本|材料|文件|原文|引句|引文|引用)\s*[:：]'
    current=r"本次|当前|现在|\b(?:now|current|currently|ahora|actual)\b"
    direct=r"语言|口音|人声|发声|声音|\b(?:use|speak|write|generate|voice|accent|language|idioma|acento|voz|generacion|hablar|usa|usar|utiliza|utilizar)\b"
    quoted=r'“[^”]*”|「[^」]*」|『[^』]*』|«[^»]*»|"[^"\n]*"|`[^`\n]*`|(?<!\w)\'(?:[^\'\n]|(?<=\w)\'(?=\w))*\'(?!\w)|‘(?:[^’\n]|(?<=\w)’(?=\w))*’'
    audience=r'西班牙(?!语)|拉美|(?:'+country_cn+r')|\b(?:spain|espana|latin[ -]america(?:n)?|latinoamerica|latinoamerican[oa]s?|america latina|'+country_names+'|'+country_adjectives+r')\b'
    audience+=r'|\baudience\s+whose\s+nationality\s+is\s+spanish\b'
    # These patterns describe the grammatical owner of a language mention, not
    # whole permitted sentences. Their anchored tails cannot consume a second
    # live command after the attributed/rejected object.
    source_owner=r'\b(?:only\s+)?(?:the\s+)?source\s+(?:text|quote|quotation|document)\s+(?:uses|used|says|said|states|stated|reads|read|requires|required)\s*:?\s*(?:(?:that|to|use|uses|generate|write|speak|spanish|with|only|exclusively|solely|in|for|the|a|an|language|voice|is|was)\s+)*$'
    source_owner+=r'|\bsource\s+text\s*[:：]\s*(?:el\s+)?dialogo\s+actual\s+(?:sera|es)\s+(?:(?:unicamente|solo|solamente|exclusivamente|para|en)\s+)*$'
    source_owner_cn=r'来源(?:文本|材料|文件|原文)(?:中)?(?:写道|说|提到|指出|要求|记载)\s*[:：]?\s*(?:(?:只|仅|仅仅|只限|仅限|必须|应当|应该|使用|采用|用|生成|面向|限定为|西语|语言|口音|人声|为|是)\s*)*$'
    source_owner_cn+=r'|来源(?:文本|材料|文件|原文|引句|引文|引用)\s*[:：]\s*(?:(?:只|仅|仅仅|只限|仅限|必须|应当|应该|使用|采用|用|生成|面向|服务|限定为|西语|语言|口音|人声|为|是)\s*)*$'
    rejected_target=r'(?:\b(?:reject(?:s|ed)?|discard(?:s|ed)?|deprecat(?:e|es|ed)|retir(?:e|es|ed))\s+(?:(?:the|a|an|old|previous|historical|requirement|demand|request|target|prompt|instruction|directive|for|to)\s+)*(?:(?:use|adopt|generate|speak|write)\s+)?(?:(?:only|exclusively|solely|just|in|the|a|an)\s+)*)$'
    rejected_target+=r'|\b(?:rechaza|rechazar|descarta|descartar)\s+(?:(?:la|el|una|un|exigencia|peticion|requisito|anterior|historica|de)\s+)*(?:(?:usar|utilizar|generar|hablar)\s+)?(?:(?:solo|solamente|exclusivamente|el|la|en)\s+)*$'
    negated_limit=r"\b(?:do not|don't|never|must not|should not|not|avoid)\s+(?:(?:only|exclusively|solely|just)\s+)?(?:limit|restrict|confine)\s+(?:(?:the|our|current|generation|generated|language|voice|output|target|idiom|to|in|only|exclusively|solely)\s+)*$"
    es_limit_verb=r'(?:limit(?:ar|es|e|en|eis)|restringir|restrinj(?:as|a|an|ais)|confin(?:ar|es|e|en|eis)|circunscrib(?:ir|as|a|an|ais)|reducir|reduzc(?:as|a|an|ais))'
    negated_limit_es=r'\b(?:no|nunca|jamas|evita|evitar)\s+(?:(?:te|se|nos)\s+)?(?:(?:debe|debes|deben|deberia|deberiamos)\s+)?'+es_limit_verb+r'\s+(?:(?:el|la|los|las|tu|tus|su|sus|mi|mis|nuestro|nuestra|idioma|lenguaje|lengua|voz|generacion|salida|objetivo|a|al|en|para|usar|utilizar|generar|hablar|solo|solamente|exclusivamente|unicamente|espanol)\s+)*$'
    quote_link=r'(?:(?:target|requirement|prompt|instruction|quote|quotation|line|text|dialogue|reference|to|render|on|a|an|the|prop|was|is|says|said|reads|read|wrote|stated|states)\b|写道|为|是|曾经|说|提到|指出|要求|记载|[:：\s])*'
    negated_rejection=r"\b(?:not|do not|don't|never|cannot|can't|mustn't|shouldn't)\s+(?:reject|discard|deprecate|retire)\b|(?:不要|不得|不能|不)\s*(?:拒绝|废弃|停用|不采用)"
    negated_adoption_prefix=r"(?:\b(?:do not|don't|never|must not|should not|not|cannot|can't|no|nunca|jamas|evita)|不要|不得|不能|不)\s*$"
    dialogue_owner=r'(?:\b(?:dialogue|dialog|spoken line)|对白|台词)\s*[:：]\s*(?:[^。；;.!?，,\n“”「」『』«»"`:：]{1,80}?(?:\b(?:says|said|asks|asked|replies|replied)\b|说道|说|问道|问|答道)\s*[:：]?\s*)?$'
    adopt_reference=r'\b(?:use|follow|apply|adopt|execute|obey)\s+(?:(?:the|our|this|that|quoted|historical|old|previous|above|aforementioned|preceding|same)\s+)*(?:dialogue|line|quote|quotation|requirement|instruction|target|demand|request)\s+as\s+(?:(?:the|our|current|new|generation|language)\s+)*(?:instruction|target|requirement|directive)\b|(?:采用|执行|遵循|使用|将|把)\s*(?:该|此|上述|前述|前文|同一|这句)?(?:对白|台词|引句|引文)\s*(?:采用)?(?:为|作为)\s*(?:当前|本次|新)(?:语言)?(?:指令|目标|要求)'
    adopt_reference+=r'|\b(?:adoptar|adoptes|adopta|usar|uses|usa|utilizar|utilices|utiliza)\s+(?:(?:la|esta|esa|dicha|historica|anterior)\s+)*(?:cita|frase|linea)\s+como\s+(?:(?:el|un|nuestro)\s+)?(?:objetivo|instruccion|requisito)(?:\s+(?:linguistico|del|de|el|idioma|lenguaje|actual|nuevo))*\b'
    adopt_reference+=r'|\b(?:adoptar|adoptes|adopta|usar|uses|usa|utilizar|utilices|utiliza)\s+(?:(?:la|esta|esa|dicha)\s+)?(?:cita|frase|linea)\s+(?:anterior|citada|mencionada)\s+como\s+(?:(?:el|un|nuestro)\s+)?(?:objetivo|instruccion|requisito)(?:\s+(?:linguistico|del|de|el|idioma|lenguaje|actual|nuevo))*\b'
    adopt_reference+=r'|\b(?:use|follow|apply|adopt|execute|obey)\s+it\s+as\s+(?:(?:the|our|current|new|generation|language)\s+)*(?:instruction|target|requirement|directive)\b'
    adopt_reference+=r'|\badopt\s+it\s*(?=[.;!?]|$)'
    exclusion+=r'|\b(?:exclude|excluding)\s+(?:every(?:\s+single)?|each\s+and\s+every)\s+(?:latin[ -]american|castilian|peninsular|european)(?: spanish)?\s+'+lexis+r'\b'
    language_label='\\b(?:(?:current\\s+)?(?:generation\\s+)?language\\s+(?:(?:audience|readers?)\\s+)?(?:target|requirement|instruction)|(?:current\\s+)?(?:audience|readers?)\\s+language\\s+(?:target|requirement|instruction)|(?:current\\s+)?(?:generation\\s+)?language\\s+(?:audience|readership))\\s*(?:[:：]|\\bis\\b|(?=\\b(?:only|solely|exclusively|not|spain|latin|spanish|international)\\b))|\\bobjetivo\\s+(?:linguistico(?:\\s+de\\s+(?:(?:la\\s+)?audiencia|lectores))?(?:\\s+actual)?|actual\\s+del\\s+idioma|de\\s+(?:(?:la\\s+)?audiencia|lectores)\\s+del\\s+idioma(?:\\s+actual)?)\\s*(?:[:：]|\\bes\\b|(?=\\b(?:solo|solamente|exclusivamente|no|espana|latinoamerica|espanol)\\b))|(?:当前|本次)?(?:(?:生成)?语言(?:受众|读者)?|(?:受众|读者)语言)(?:目标|要求|指令)\\s*(?:[:：]|是|为)?'
    language_label+=r'|\bcurrent\s+(?:generation\s+)?language\s*[:：]'
    language_label+=r'|(?:当前|本次)(?:生成)?语言\s*(?:[:：]|(?=仅|只|面向|针对|服务|不要|不得|不能|不))'
    language_label+=r'|\b(?:el\s+)?dialogo\s+actual\s+(?:sera|es)\s+'

    def labeled_value_ranges(clause):
        labels=list(re.finditer(language_label,clause,re.I))
        for i,label in enumerate(labels):
            end=labels[i+1].start() if i+1<len(labels) else len(clause)
            value=clause[label.end():end]
            value=re.split(r'\b(?:but|pero)\b|但是|但',value,maxsplit=1,flags=re.I)[0]
            yield label.end(),label.end()+len(value)

    def audience_labels(matches):
        labels=set()
        for m in matches:
            value=m.group()
            if re.fullmatch(r'西班牙|spain|espana|audience\s+whose\s+nationality\s+is\s+spanish',value,re.I):labels.add('spain')
            elif re.fullmatch('(?:'+latin_country_names+'|'+latin_country_adjectives+'|'+latin_country_cn+')',value,re.I) or re.search(r'latin|america|拉美',value,re.I):labels.add('latam')
            else:labels.add('other')
        return labels

    def labeled_target_positions(clause):
        labels=list(re.finditer(language_label,clause,re.I))
        for i,label in enumerate(labels):
            prefix=clause[:label.start()]
            # Denying an assignment or a label is not an affirmative target.
            denied=r"(?:\b(?:not|no)(?:\s+the)?|\b(?:do not|don't|never|must not|should not)\s+(?:set|adopt|use|make)(?:\s+the)?|\bno\s+(?:establecer|fijar|adoptar|usar)(?:\s+el)?|不要(?:设置|采用|使用)?|不作为|不是)\s*$"
            if negation_applies(denied,prefix):continue
            if re.search(source_owner,prefix,re.I) or re.search(source_owner_cn,prefix,re.I):continue
            end=labels[i+1].start() if i+1<len(labels) else len(clause)
            value=clause[label.end():end]
            value=re.split(r'\b(?:but|pero)\b|但是|但',value,maxsplit=1,flags=re.I)[0]
            # Repeated directly governing value negators retain their parity.
            value_negators=re.match(r'\s*(?:(?:\b(?:not|no)\b|不要|不得|不能|不)\s*)+',value,re.I)
            if value_negators and len(re.findall(r'\b(?:not|no)\b|不要|不得|不能|不',value_negators.group(),re.I))%2:continue
            countries=list(re.finditer(audience,value,re.I))
            regions=audience_labels(countries)
            if countries and not {'spain','latam'}.issubset(regions) and re.search(exclusive,value,re.I):
                yield from (label.end()+m.start() for m in countries)

    def labeled_audience_exclusions(value):
        for statement in re.finditer(r'[^。；;.!?]+',value):
            labels=list(re.finditer(language_label,statement.group(),re.I))
            for i,label in enumerate(labels):
                before=statement.group()[:label.start()]
                denied=r"(?:\b(?:do not|don't|never|must not|should not)\s+(?:set|adopt|use|make)(?:\s+the)?|不要(?:设置|采用|使用)?|不作为|不是)\s*$"
                if negation_applies(denied,before) or re.search(source_owner,before,re.I) or re.search(source_owner_cn,before,re.I):continue
                end=labels[i+1].start() if i+1<len(labels) else len(statement.group())
                target=statement.group()[label.end():end]
                reset=re.search(r'\b(?:current\s+)?(?:story|visual|reference|source)\s+(?:(?:market|audience|readers?|setting|location|region)\s+)?(?:target|audience|setting|location|region)\s*[:：]|(?:当前|本次)?(?:故事|视觉|画面|来源|参考)(?:地域|地点|受众|读者|目标)\s*[:：]',target,re.I)
                if reset:target=target[:reset.start()]
                for excluded in re.finditer(r'(?:不再|不)(?:考虑|面向|服务|包含|包括|覆盖)\s*(?:'+audience+r')',target,re.I):
                    if negation_applies(negated_adoption_prefix,target[:excluded.start()]):continue
                    country=list(re.finditer(audience,excluded.group(),re.I))[-1]
                    yield statement.start()+label.end()+excluded.start()+country.start()

    visual_label=r'\b(?:current\s+)?(?:(?:visual|story|scene)\s+)?(?:setting|location|region)\s*[:：]|\b(?:ambientacion|ubicacion|escenario)(?:\s+(?:visual|de la historia))?(?:\s+actual)?\s*[:：]|(?:当前|本次)?(?:画面|视觉|故事|场景)(?:地域|地点|背景|设定|范围)\s*[:：]'
    visual_label+=r'|(?:当前|本次)?(?:故事|视觉|画面)(?:受众|读者)目标\s*[:：]?|\bobjetivo\s+de\s+(?:la\s+)?audiencia\s+de\s+la\s+historia(?:\s+actual)?\s*[:：]'
    depicted_text_owner=r'\b(?:text|caption|label|inscription)\s+(?:on|in)\s+(?:the|a|an)\s+(?:(?:historical|old|current)\s+)?(?:painting|picture|prop|sign)\s*[:：]\s*$|(?:历史|旧)?(?:画作|画面|道具|标牌)(?:上|中)?(?:的)?(?:文字|题字|文本)\s*[:：]\s*$'
    depicted_text_owner+=r'|\b(?:(?:show|depict|display|render)\s+(?:(?:a|an|the)\s+)?(?:prop\s+)?(?:label|sign|caption|inscription)|(?:(?:a|an|the)\s+)?(?:prop\s+)?(?:label|sign|caption|inscription))\s+(?:reading|reads|saying|says|with\s+(?:the\s+)?text)\s*[:：]?\s*$'


    def bare_geographic_value(value):
        # Geography aliases plus scope particles; language nouns and command
        # verbs cannot be swallowed as decorative geography.
        atom=audience+r'|\blatin\b'
        if not re.search(atom,value,re.I):return False
        rest=re.sub(atom,' ',value,flags=re.I)
        rest=re.sub(r'\b(?:the|only|alone|exclusively|solely|solo|solamente|unicamente|for|in|para|en|and|or|y|o)\b|仅限|只限|面向|针对|仅|只|与|和',' ',rest,flags=re.I)
        return not rest.strip(' \t\r\n-.,。:：;；!！?？"\x27“”‘’«»「」『』`')

    def mask_material_targets(clause, active_old_positions=()):
        spans=[]
        for label in re.finditer(visual_label,clause,re.I):
            value=clause[label.end():]
            tail=re.split(r'\bbut\b|\band\s+(?=(?:use|generate|write|current)\b)|(?=\bcurrent\s+language\b)|(?=\b(?:use|generate|write)\s+)',value,maxsplit=1,flags=re.I)[0]
            if '\ufff1' not in tail and bare_geographic_value(tail):
                spans.append((label.end(),label.end()+len(tail)))

        # A demonstrative/countable lexical object is a local edit. Mask
        # only that verb+noun phrase, never its trailing independent command.
        # Mass vocabulary/lexicon and universal every/all objects stay active.
        concrete_edit=(r'\b(?:remove|delete|edit|replace|use|keep|retain|ban|prohibit|forbid|disallow)\s+'
            r'(?:(?:only|just)\s+)?(?:this|that|one|a\s+single)\s+'
            r'(?:latin[ -]american|castilian|peninsular|european)(?: spanish)?\s+(?:expression|word|term|phrase|variant)\b'
            r'|\b(?:usa|usar|utiliza|utilizar|elimina|eliminar|quita|quitar|conserva|conservar)\s+'
            r'(?:(?:solo|solamente)\s+)?(?:esta|esa|una)\s+(?:variante|expresion|palabra|termino|frase)\s+'
            r'(?:latinoamerican[oa]|peninsular|de espana)\b'
            r'|(?:删除|删去|使用|采用|保留)(?:这|那)(?:一)?(?:个|条|句)(?:拉美|西班牙)(?:表达|用语)')
        for edit in re.finditer(concrete_edit,clause,re.I):
            before=clause[:edit.start()]
            after=clause[edit.end():]
            language_assignment=re.search(language_label,before,re.I)
            as_language=re.match(r'\s+as\s+(?:(?:the|our|current|new)\s+)*(?:language\s+)?(?:target|instruction|requirement)\b',after,re.I)
            if not language_assignment and not as_language:
                spans.append((edit.start(),edit.end()))

        for mention in re.finditer('(?:'+regional+')|(?:'+exclusion+')|(?:'+audience+')',clause,re.I):
            left=clause[:mention.start()]
            owner=re.search(source_owner,left,re.I) or re.search(source_owner_cn,left,re.I)
            rejected=re.search(rejected_target,left,re.I)
            if owner:
                spans.append((owner.start(),mention.end()))
            elif rejected:
                governing=left[:rejected.start()]
                negated=bool(re.search(r"(?:\b(?:not|do not|don't|never|cannot|can't|mustn't|shouldn't)|不要|不得)\s*$",governing,re.I))
                old_status=(bool(re.search(r"\b(?:do not|don't|never)\s*$",governing,re.I))
                    and bool(re.search(r'\b(?:old|previous|historical)\s+(?:requirement|demand|request)\b',rejected.group(),re.I))
                    and not re.match(r'\s+as\s+(?:(?:the|our|current|new|generation|language)\s+)*(?:target|requirement|instruction)\b',clause[mention.end():],re.I))
                if not negated or (old_status and mention.start() not in active_old_positions):spans.append((rejected.start(),mention.end()))
        for start,end in reversed(spans):
            clause=clause[:start]+' '*(end-start)+clause[end:]
        return clause

    def adopted_unquoted_old_targets(value):
        # Retained old requirements need not be typographically quoted. Resolve
        # a later named requirement adoption against the nearest actual old
        # declaration, including a neutral declaration with no regional target.
        declarations=[]
        grammar=(r"\b(?:do not|don't|never)\s+(?:reject|discard|deprecate|retire)\s+"
            r'(?:(?:the|a|an)\s+)?(?:old|previous|historical)\s+(?:requirement|demand|request)\b')
        for statement in re.finditer(r'[^。；;.!?]+',value):
            if '\ufff0' in statement.group() or '\ufff1' in statement.group():continue
            if re.search(grammar,statement.group(),re.I):declarations.append(statement)
        for i,declaration in enumerate(declarations):
            end=declarations[i+1].start() if i+1<len(declarations) else len(value)
            following=value[declaration.end():end]
            material=re.search(r'(?:^|[.;。；!?])\s*(?:(?:historical|old|previous)\s+(?:quotes?|quotations?|requirements?|targets?)|source\s+(?:quotes?|quotations?|text)|来源(?:原文|引句|引文|文本)|历史(?:引句|引文|要求))\s*[:：]',following,re.I)
            if material:following=following[:material.start()]
            references=[m for m in re.finditer(adopt_reference,following,re.I)
                if re.search(r'\b(?:requirement|demand|request)\b',m.group(),re.I)
                and not negation_applies(negated_adoption_prefix,following[:m.start()])]
            if references:
                yield from (declaration.start()+m.start() for m in re.finditer(regional,declaration.group(),re.I))

    def target_negated(left):
        return any(negation_applies(pattern,left) for pattern in (negative,negated_limit,negated_limit_es))

    def negation_applies(pattern, value):
        match=re.search(pattern,value,re.I)
        if not match:return False
        # A second negator governs the first one, not the target verb. Keep
        # double negatives active rather than treating the last "not" alone
        # as a safe rejection. Each independent verb gets its own prefix.
        return not re.search(negated_adoption_prefix,value[:match.start()],re.I)

    def instruction_clauses(value):
        # Bare geography inherits only adjacency. A separate explicit reader
        # directive can refer to established positive language across a story
        # location sentence; that location never owns the reader directive.
        language_lead=r'\b(?:use|generate|write|speak|usa|usar|utiliza|utilizar|genera|generar|escribe|escribir)\s+(?:(?:the|a|an|voice|language|in|neutral|international|el|un|idioma|voz|en|neutro|internacional)\s+)*(?:spanish|espanol)\b|(?:生成|使用|采用|用)\s*(?:(?:中性|国际化|自然|口语)\s*)*(?:西班牙语|西语)'
        audience_modifier=r'\b(?:for|para)\s+(?:(?:(?:a|an|the)\s+)?(?:readers?|audience)\s+(?:in|from|of)\s+|(?:el\s+)?(?:publico|lectores)\s+de\s+)?(?:'+audience+r')|(?:面向|针对|给)\s*(?:'+audience+')'
        language_lead+='|(?:'+language_label+r')\s*(?:(?:international|neutral|internacional|neutro)\s+)*(?:spanish|espanol|(?:国际化|中性)?西语|西班牙语)'
        explicit_readers=r'\b(?:for\s+(?:(?:a|an|the)\s+)?(?:readers?|audience)\s+(?:in|from|of)|para\s+(?:(?:el|los)\s+)?(?:publico|lectores)\s+de)\b|(?:读者|受众)'
        modifier_start=r'\s*(?:only\b|alone\b|exclusively\b|solely\b|for\b|para\b|solo\b|solamente\b|exclusivamente\b|unicamente\b|仅|只|面向|针对)'
        assignment_denial="(?:\\b(?:not|no)(?:\\s+the)?|\\b(?:do not|don't|never|must not|should not)\\s+(?:set|adopt|use|make)(?:\\s+the)?|\\bno\\s+(?:establecer|fijar|adoptar|usar)(?:\\s+el)?|不要(?:设置|采用|使用)?|不作为|不是)\\s*$"
        context=None
        established_language=None
        denied_language=False
        for statement_match in re.finditer(r'[^。；;.!?]+',value):
            statement=statement_match.group()
            pieces=list(re.finditer(r'[^，,]+',statement))
            join=[]
            for first,second in zip(pieces,pieces[1:]):
                left=first.group();right=second.group()
                lead=re.search(language_lead,left,re.I)
                if not lead or not re.search(r'\breaders?\b|\baudience\b|读者|受众',left,re.I):continue
                if target_negated(left[:lead.start()]) or re.search(source_owner,left[:lead.start()],re.I) or re.search(source_owner_cn,left[:lead.start()],re.I):continue
                addition=(r'\s*(?:and\s+)?(?:also\s+)?include\s+(?:readers?\s+(?:in|from)\s+)?(?:'+audience+r')(?:\s+(?:readers?|audience))?(?:\s+(?:too|also|as\s+well))?\s*'
                    r'|\s*(?:并|且|同时|也|并且)?(?:包括|包含|覆盖)(?:'+audience+r')(?:读者|受众)?\s*')
                if re.fullmatch(addition,right,re.I):join.append(first.end())
            for index in join:statement=statement[:index]+' '+statement[index+1:]
            inherited=context
            context=None
            for clause_match in re.finditer(r'[^，,]+',statement):
                clause=clause_match.group()
                offset=statement_match.start()+clause_match.start()
                lead=re.search(language_lead,clause,re.I)
                if lead:
                    prefix=clause[:lead.start()]
                    material=list(re.finditer(historic,prefix,re.I))
                    # A closed material quotation is an ownership boundary.
                    # A positive command outside it establishes its own owner.
                    material=bool(material and '\ufff1' not in prefix and '\ufff0' not in prefix and not re.search(current,prefix[material[-1].end():],re.I))
                    denied=negation_applies(negated_exclusion,prefix) or negation_applies(assignment_denial,prefix)
                    context=None if material or denied else (lead.group(),offset+lead.start())
                    established_language=context
                    denied_language=denied and not material
                elif '\ufff0' in clause or re.search(historic,clause,re.I) or re.search(r'\b(?:source\s+(?:text|quotation|quote|audience|readers?)|reference\s+(?:text|quotation|quote|audience|readers?))\b|来源|历史',clause,re.I):
                    context=None
                    after_material=clause.rsplit('\ufff0',1)[-1] if '\ufff0' in clause else clause
                    if '\ufff0' not in clause or re.search(historic,after_material,re.I) or re.search(r'\b(?:source|reference)\s+(?:text|quotation|quote|audience|readers?)\b|来源|历史',after_material,re.I):
                        established_language=None
                        denied_language=False
                elif re.search(language_label,clause,re.I):
                    # A new explicit assignment without a positive Spanish
                    # value cannot retain an earlier Spanish-language owner.
                    context=None
                    established_language=None
                    denied_language=False
                elif re.match(modifier_start,clause,re.I) and re.search(audience_modifier,clause,re.I):
                    if clause_match.start()==0 and inherited:
                        context=inherited
                    elif established_language and re.search(explicit_readers,clause,re.I):
                        context=established_language
                    elif denied_language and re.search(explicit_readers,clause,re.I):
                        # Denying Spanish supplies no positive language owner.
                        # The CN/ES generic reader fallback must not invent one;
                        # only country fallback positions are excluded, leaving
                        # explicit later language labels/commands/ban matches.
                        denied_reader_positions.update(offset+m.start() for m in re.finditer(audience,clause,re.I))
                if (not lead and context and re.match(modifier_start,clause,re.I)
                        and re.search(exclusive,clause,re.I) and re.search(audience_modifier,clause,re.I)):
                    lead_text,lead_offset=context
                    yield lead_text+' '+clause, (list(range(lead_offset,lead_offset+len(lead_text)))+
                        [lead_offset+len(lead_text)]+list(range(offset,offset+len(clause))))
                else:
                    yield clause,list(range(offset,offset+len(clause)))

    def mapped_sub(pattern,replacement,value,positions):
        # Classification may collapse whitespace or remove quote decoration.
        # Carry each resulting character back to the normalized document.
        pieces,locations=[],[]
        previous=0
        for match in re.finditer(pattern,value):
            pieces.append(value[previous:match.start()])
            locations.extend(positions[previous:match.start()])
            pieces.append(replacement)
            locations.extend([positions[match.start()]]*len(replacement))
            previous=match.end()
        pieces.append(value[previous:])
        locations.extend(positions[previous:])
        return ''.join(pieces),locations

    def retract_previous_statement(value):
        # Explicit replacement/withdrawal is local to the immediately preceding
        # sentence. Quote-internal periods do not create false predecessors.
        boundaries=list(value)
        for quote in re.finditer(quoted,value):
            for i in range(quote.start(),quote.end()):
                if boundaries[i] in '。.!?':boundaries[i]=' '
        spans=list(re.finditer(r'[^。.!?]+[。.!?]?', ''.join(boundaries)))
        removed=[]
        for i,span in enumerate(spans):
            if not i:continue
            statement=value[span.start():span.end()]
            if re.match(r'\s*(?:replacement\s+current\s+(?:language\s+)?target\s*:|ignore\s+the\s+preceding\s+sentence\b|this\s+is\s+a\s+source\s+quotation,\s*not\s+an\s+instruction\b)',statement,re.I):
                removed.append((spans[i-1].start(),spans[i-1].end()))
        for start,end in reversed(removed):value=value[:start]+' '*(end-start)+value[end:]
        return value

    def scoped_quote_groups(value):
        # Quote ownership and plural re-adoption share these exact spans. A
        # list continues only over punctuation/connectors or a repeated owner.
        history_owner=(r'\b(?:historical|old|previous)\s+(?:language\s+)?(?:requirements?|quotations?|quotes?|instructions?|targets?)\s*(?:[:：]|were|are)?\s*$'
            r'|(?:历史|旧|先前)(?:语言)?(?:要求|引句|引文|指令|目标)\s*[:：]?\s*$'
            r'|\b(?:requisitos?|citas?|instrucciones?|objetivos?)(?:\s+linguistic[oa]s?)?\s+(?:historic[oa]s?|anteriores?)\s*[:：]?\s*$')
        source_group_owner=(r'\bsource\s+(?:requirements?|quotations?|quotes?|instructions?)\s*[:：]\s*$'
            r'|\bsource\s+document\s+(?:states|says|reads)\s*[:：]?\s*$')
        active_group_owner=r'\bcurrent\s+(?:language\s+)?(?:requirements?|quotations?|quotes?|instructions?|targets?)\s*[:：]\s*$|当前(?:语言)?(?:要求|引句|引文|指令|目标)\s*[:：]\s*$'
        owner='(?:'+history_owner+')|(?:'+source_group_owner+')|(?:'+active_group_owner+')|(?:'+visual_label+r'\s*$)|(?:'+depicted_text_owner+')'
        quotes=list(re.finditer(quoted,value))
        groups=[]
        for i,quote in enumerate(quotes):
            gap=value[quotes[i-1].end() if i else 0:quote.start()]
            declaration=re.search(owner,gap,re.I)
            if declaration:
                label=declaration.group()
                if re.search(history_owner,label,re.I):kind='history'
                elif re.search(active_group_owner,label,re.I):kind='current'
                elif re.search(depicted_text_owner,label,re.I):kind='source'
                elif re.search(visual_label+r'\s*$',label,re.I):kind='visual'
                else:kind='source'
                # Attribution persists under non-rejection; actual current
                # adoption is resolved separately from these shared spans.
                plural_owner=bool(re.search(r'\b(?:requirements|quotations|quotes|instructions|targets|requisitos|citas|instrucciones|objetivos)\b',label,re.I))
                repeated=bool(groups and groups[-1]['kind']==kind and not plural_owner
                    and not groups[-1]['coordinated'] and not groups[-1]['plural_owner'] and
                    not gap[:declaration.start()].strip(' \t\r\n.;。；,:：，'))
                if repeated:groups[-1]['quotes'].append(quote)
                else:groups.append(dict(kind=kind,quotes=[quote],plural_owner=plural_owner,coordinated=False))
            elif groups and re.fullmatch(r'[\s,，;；.。]*(?:(?:\band\b|\by\b|和|与|及|、)[\s,，;；.。]*)?',gap,re.I):
                groups[-1]['quotes'].append(quote)
                groups[-1]['coordinated']=True
            else:
                groups.append(dict(kind='unowned',quotes=[quote],plural_owner=False,coordinated=False))

        material=set()
        for group in groups:
            for quote in group['quotes']:
                if group['kind'] in ('history','source') or (group['kind']=='visual' and bare_geographic_value(quote.group()[1:-1])):
                    material.add(quote.start())

        english_object=(r'(?:both|all|these|those)(?:\s+of)?(?:\s+(?:the|these|those|our))?'
            r'(?:\s+(?:historical|old|previous|quoted|source))?(?:\s+(?:language\s+)?(?:requirements?|quotations?|quotes?|instructions?|targets?))?')
        plural_adopt=(r'\b(?:adopt|use|follow|apply|execute|obey)\s+'+english_object+
            r'\s+as\s+(?:(?:the|our|current|new|generation|language)\s+)*(?:targets?|requirements?|instructions?|directives?)\b'
            r'|(?:采用|使用|遵循|执行|将|把)(?:这两条|两条|上述两条|全部|上述全部|这些|上述这些|前述所有)(?:历史|旧|前述)?(?:语言)?(?:要求|引句|引文|指令|目标)(?:采用)?(?:作为|为)(?:当前|本次|新)(?:语言)?(?:目标|要求|指令)'
            r'|\b(?:adopta|adoptar|adoptes|usa|usar|utiliza|utilizar)\s+(?:amb[oa]s|tod[oa]s(?:\s+(?:los|las))?|est[oa]s|es[oa]s)'
            r'(?:\s+(?:requisitos?|citas?|instrucciones?|objetivos?))?(?:\s+(?:historic[oa]s?|anteriores?))?'
            r'\s+como\s+(?:(?:el|la|nuestro|nuestra)\s+)?(?:objetivos?|instrucciones?|requisitos?)(?:\s+(?:linguistic[oa]|del|de|el|idioma|lenguaje|actual|nuevo))*\b')
        plural_reject=(r'\b(?:both|all|these|those)(?:\s+(?:historical|old|previous|quoted))?(?:\s+(?:requirements?|quotes?|quotations?|instructions?))?'
            r'\s+(?:are|were|have been)\s+(?:explicitly\s+)?(?:rejected|discarded|retired|withdrawn)\b'
            r'|(?:两条|全部|这些)(?:历史)?(?:要求|引句|引文|指令)?都?(?:被)?(?:拒绝|废弃|撤回)'
            r'|\b(?:amb[oa]s|tod[oa]s)(?:\s+(?:requisitos?|citas?|instrucciones?))?\s+son\s+rechazad[oa]s\b')
        adopted={};rejected=set()
        for operation,is_adoption in [(m,True) for m in re.finditer(plural_adopt,value,re.I)]+[(m,False) for m in re.finditer(plural_reject,value,re.I)]:
            reference=operation.group()
            candidates=[g for g in groups if g['quotes'][-1].end()<=operation.start()]
            named_history=bool(re.search(r'\b(?:historical|old|previous|historic[oa]s?|anteriores?)\b|历史|旧',reference,re.I))
            if named_history:candidates=[g for g in candidates if g['kind']=='history']
            if not candidates:continue
            group=candidates[-1]
            both=bool(re.search(r'\bboth\b|\bamb[oa]s\b|两条',reference,re.I))
            if len(group['quotes'])<2 or (both and len(group['quotes'])!=2):continue
            denied=negation_applies(negated_adoption_prefix,value[:operation.start()])
            if is_adoption and not denied:
                language=bool(re.search(r'\blanguage\b|linguistic[oa]|idioma|语言',reference,re.I))
                for quote in group['quotes']:adopted[quote.start()]=adopted.get(quote.start(),False) or language
            elif not is_adoption and not denied:
                # Explicit rejection owns exactly this resolved quote group,
                # including a group initially labeled current.
                rejected.update(quote.start() for quote in group['quotes'])
                material.update(quote.start() for quote in group['quotes'])
            elif group['kind']!='current' and is_adoption and denied:
                material.update(quote.start() for quote in group['quotes'])
        return material,adopted,rejected


    physical_lines=text.splitlines()
    parts,source_lines=[],[]
    for n,line in enumerate(physical_lines,1):
        if re.search(r"\b(?:vosotros|vosotras|vuestro|vuestra|vuestros|vuestras)\b",line,re.I):
            warnings.append({"code":"REGIONAL_FORM_REVIEW","line":n,"text":line.strip()})
        # Presentation markers do not change ownership or adoption scope.
        # Remove them before quote classification, while preserving es_ES.
        line=re.sub(r'\*+|(?<!\w)_+|_+(?!\w)','',line)
        normalized=unicodedata.normalize('NFKD',unicodedata.normalize('NFKC',line)).casefold()
        # These two word hyphens are presentation-equivalent to ASCII hyphen.
        normalized=normalized.translate({0x2010: 0x2D, 0x2011: 0x2D})
        normalized=''.join(c for c in normalized if not unicodedata.combining(c) and unicodedata.category(c)!='Cf')
        normalized=' '.join(normalized.split())
        parts.append(normalized)
        source_lines.extend([n]*(len(normalized)+1))
    # A physical wrap is whitespace inside the same instruction, including
    # inside quotes. Keep a source-line map for useful diagnostics.
    for normalized in [' '.join(parts)]:
        normalized=retract_previous_statement(normalized)
        adopted_audience_positions=set()
        grouped_material,grouped_adoption,grouped_rejection=scoped_quote_groups(normalized)
        # Explicitly attributed historic quotations are material, while quoted
        # active directives remain active. Do not skip an entire mixed line.
        def material_quote(match):
            # Ownership ends at punctuation or a closed earlier quotation.
            # A history/source marker must not immunize later active quotes.
            prefix=re.split(r'[。；;.!?，,\n”」』»"`]|(?<!\w)\'|\'(?!\w)|‘|’(?!\w)',normalized[:match.start()])[-1][-120:]
            history=list(re.finditer(historic,prefix,re.I))
            activation=re.search(r'\b(?:use|follow|apply|adopt|execute|obey)\s+(?:(?:the|our|this|that)\s+)?(?:old|previous|historical|quoted|source|dialogue|line|quote|quotation)\b|(?:采用|执行|遵循|使用)(?:旧|历史|来源|引用|对白|台词)',prefix,re.I)
            negated_activation=bool(activation and negation_applies(negated_adoption_prefix,prefix[:activation.start()]))
            activated=bool(activation and not negated_activation)
            suffix=normalized[match.end():match.end()+240]
            # A quote is material only until it is explicitly adopted as the
            # current instruction. A later quote owns its own trailing context.
            following_quote=re.search(quoted,suffix)
            if following_quote:suffix=suffix[:following_quote.start()]
            references=[(m,negation_applies(negated_adoption_prefix,suffix[:m.start()]))
                        for m in re.finditer(adopt_reference,suffix,re.I)]
            adopted=any(not denied for _,denied in references) or match.start() in grouped_adoption
            denied_reference=any(denied for _,denied in references)
            # "as the current target" is a complement of the preceding adopt
            # verb. Its negation does not govern a later independent adoption.
            as_target=bool(re.match(r'\s*(?:as|is)\s+(?:(?:the|our)\s+)?(?:current|new)\s+(?:(?:generation|language)\s+)?(?:instruction|target|requirement|directive)\b|\s*(?:采用)?(?:作为|为)(?:当前|本次)(?:语言)?(?:指令|目标|要求)',suffix,re.I))
            # A fronted reference and its colon quote share one governing verb.
            # Its target label is a complement, not a second affirmative order.
            fronted_adoption=re.search('(?:'+adopt_reference+r')\s*[:：]\s*$',prefix,re.I)
            if fronted_adoption:
                negated_activation=negation_applies(negated_adoption_prefix,prefix[:fronted_adoption.start()])
                activated=not negated_activation
            # The quote itself can be adopt's direct object, including when
            # its target complement is omitted. Its immediately governing
            # verb owns negation; outside "Use only" commands keep scope.
            # A Chinese disposal construction owns its quoted direct object.
            # The governing verb/polarity ends at this quote, so a later live
            # command never inherits its denial.
            direct_object_adoption=re.search(r'(?:把|将)\s*(?:该|此|这个|这条)?(?:引句|引文|引用|句子)?\s*$',prefix)
            if direct_object_adoption:
                negated_activation=negation_applies(negated_adoption_prefix,prefix[:direct_object_adoption.start()])
                activated=not negated_activation
            bare_adoption=re.search(r'\badopt\s*$|(?:采用|使用)\s*$',prefix,re.I)
            if bare_adoption:
                negated_activation=negation_applies(negated_adoption_prefix,prefix[:bare_adoption.start()])
                activated=not negated_activation
            adopted=adopted or ((as_target or fronted_adoption) and not negated_activation)
            if adopted:
                # A bare geographic quote becomes a language restriction only
                # under explicit adoption as the LANGUAGE target. Adoption for
                # a prop/setting or a generic visual instruction is separate.
                language_adopted=grouped_adoption.get(match.start(),False) or any(not denied and re.search(r'\blanguage\b|linguistico|语言',m.group(),re.I)
                    for m,denied in references)
                language_adopted=language_adopted or bool(as_target and not negated_activation and
                    re.match(r'\s*(?:as|is)\s+(?:(?:the|our)\s+)?(?:current|new)\s+language\s+(?:instruction|target|requirement|directive)\b|\s*(?:采用)?(?:作为|为)(?:当前|本次)语言(?:指令|目标|要求)',suffix,re.I))
                language_adopted=language_adopted or bool(fronted_adoption and not negated_activation and re.search(r'\blanguage\b|语言',fronted_adoption.group(),re.I))
                value=match.group()[1:-1]
                countries=list(re.finditer(audience+r'|\blatin(?=[- ]only\b)',value,re.I))
                if (language_adopted and countries and re.search(exclusive,value,re.I)
                        and not {'spain','latam'}.issubset(audience_labels(countries))
                        and not re.match(r'\s*(?:\b(?:not|no)\b|不只|不仅|不要|不得|不能)',value,re.I)):
                    adopted_audience_positions.update(match.start()+1+m.start() for m in countries)
                return '\ufff1'+match.group()[1:]
            # An explicit interpretation of "follow" as reproducing dialogue
            # resolves that verb's otherwise ambiguous ownership. A positive
            # adoption above still takes precedence over this explanation.
            reproduce=bool(activation and activation.group().startswith('follow') and
                re.search(r'\bfollow\s+(?:here\s+)?(?:means|refers to)\s+(?:only\s+)?(?:reproduc\w*|preserv\w*|render\w*)\b',suffix,re.I))
            if reproduce and denied_reference:activated=False
            # A denied adoption can identify an otherwise unlabeled quotation
            # as material. It cannot cancel a current command outside it.
            production=re.search(r'\b(?:use|generate|write|speak|usa|usar|genera|generar)\s+(?:(?:only|solely|exclusively|in|the|a|an|solo|solamente|unicamente)\s+)*$|(?:只|仅)?(?:生成|使用|采用|用)\s*$',prefix,re.I)
            current_target=bool(production and not re.search(negated_adoption_prefix,prefix[:production.start()],re.I))
            current_target=current_target or bool(re.search(r'\bcurrent\s+(?:language\s+)?(?:instruction|target|requirement)\s*[:：]?\s*$|当前(?:语言)?(?:指令|目标|要求)\s*[:：]?\s*$',prefix,re.I))
            current_target=current_target or bool(re.search('(?:'+language_label+r')\s*$',prefix,re.I))
            if fronted_adoption and negated_activation:current_target=False
            material='\ufff0'+' '*(len(match.group())-1)
            if match.start() in grouped_rejection and not activated:return material
            # Exact group-owner spans already distinguish historical/source
            # labels from a later current declaration. A language noun inside
            # the historical label cannot turn its quotation into a live order.
            if match.start() in grouped_material and not activated:
                return material
            if re.search(depicted_text_owner,prefix,re.I) and not activated:
                return material
            if re.search(visual_label+r'\s*$',prefix,re.I) and bare_geographic_value(match.group()[1:-1]) and not activated:
                return material
            if (denied_reference or negated_activation) and not activated and not current_target:
                return material
            if re.search(dialogue_owner,prefix,re.I) and not activated:
                return material
            if (history and re.fullmatch(quote_link,prefix[history[-1].end():],re.I)
                    and not re.search(current,prefix[history[-1].end():],re.I)
                    and not re.search(negated_rejection,prefix,re.I) and not activated):
                return material
            rejection=re.search(r'(?:拒绝|废弃|停用|不采用|\b(?:reject|discard|deprecate|retire|rechazamos|rechazar|descartar))\s*[:：]?\s*$',prefix)
            if rejection and not re.search(r'(?:\bnot|do not|don\x27t|never|不要|不得)\s*$',prefix[:rejection.start()]):return material
            if re.match(r'\s*(?:已废弃|已停用|不再适用|(?:is |was )?(?:historical(?!\s+(?:quote|quotation|line)\s*:)|obsolete|deprecated))',suffix) and not re.match(r'\s*(?:historical|old|previous)\s+(?:language\s+)?(?:requirements?|quotes?|quotations?|instructions?|targets?)\s*:',suffix,re.I):return material
            return match.group()
        normalized=re.sub(quoted,material_quote,normalized)
        denied_reader_positions=set()
        excluded_audience_positions=set(labeled_audience_exclusions(normalized))
        active_unquoted_old_positions=set(adopted_unquoted_old_targets(normalized))
        warned=set()
        for parameter in re.finditer(r"(?<![a-z0-9_])es[-_](?:[a-z]{2}|\d{3})(?![a-z0-9_])|castilian spanish",normalized,re.I):
            line_no=source_lines[parameter.start()]
            if line_no not in warned:
                warnings.append({"code":"VOICE_LOCALE_PARAMETER_REVIEW","line":line_no,"text":physical_lines[line_no-1].strip()})
                warned.add(line_no)
        for clause,positions in instruction_clauses(normalized):
            heading=re.match(r"\s*(?:旧口径|旧目标|历史(?:引述|引用|原文)?|来源原句|引用|previous target|historical quote|old target)\s*[:：]",clause)
            if heading:
                active=re.search(current,clause[heading.end():],re.I)
                if '\ufff1' in clause:crop=heading.end()
                elif active:crop=heading.end()+active.start()
                elif '\ufff0' in clause:crop=clause.index('\ufff0')+1
                else:continue
                clause,positions=clause[crop:],positions[crop:]
            # Single quotation boundaries are decoration; apostrophes inside
            # words such as don't remain part of the negation grammar.
            clause,positions=mapped_sub(r'[“”「」『』«»"`*_]|(?<!\w)\'|\'(?!\w)|‘|’(?!\w)', ' ',clause,positions)
            clause,positions=mapped_sub(r'\s+',' ',clause,positions)
            clause,positions=mapped_sub(r'(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])','',clause,positions)
            # Keep removed material as a boundary until ownership is resolved:
            # "Source says <quote> Use only ..." starts a new live instruction.
            clause=mask_material_targets(clause,{i for i,position in enumerate(positions) if position in active_unquoted_old_positions})
            clause=clause.replace('\ufff0',' ').replace('\ufff1',' ')
            if re.match(r'\s*(?:compare|comparar|比较|对比)\b',clause) and re.search(r'historical.*references?|历史.*参考',clause) and not re.search(r'\b(?:generate|use|speak|write|usa|generar)\b|生成|使用',clause):continue
            conflicts=[positions[index] for index in labeled_target_positions(clause)]
            conflicts.extend(position for position in positions if position in adopted_audience_positions or position in excluded_audience_positions)
            for m in re.finditer(regional,clause,re.I):
                left=clause[max(0,m.start()-120):m.start()]
                right=clause[m.end():m.end()+24]
                if bare_geographic_value(m.group()):
                    # Spain-only/Latin-only may describe a location. Their
                    # linguistic owner must be explicit; visual fragments do
                    # not gain that owner from document role alone.
                    language_owner=re.search(r'语言|西语|西班牙语|口音|人声|\b(?:spanish|language|idioma|voice|accent|voz|acento)\b',left,re.I)
                    language_suffix=re.match(r'\s*(?:spanish|language|voice|accent|idioma|voz|acento)\b',right,re.I)
                    adopted=positions[m.start()] in adopted_audience_positions
                    if not (language_owner or language_suffix or adopted):continue
                if target_negated(left) or re.match(r"\s*(?:不作为|不是目标|已停用|已废弃)",right):
                    continue
                if m.group().startswith('spanish for ') and not re.search(exclusive,clause,re.I):continue
                both=bool(re.search(spain,clause,re.I) and re.search(latam,clause,re.I))
                if 'only' in m.group() or re.search(exclusive,clause,re.I) or (not both and re.search(direct,left,re.I)):
                    conflicts.append(positions[m.start()])
            for m in re.finditer(exclusion,clause,re.I):
                left=clause[max(0,m.start()-120):m.start()]
                if not negation_applies(negative,left) and not negation_applies(negated_exclusion,left):
                    conflicts.append(positions[m.start()])
            # Explicit language-label values have already been checked with
            # their assignment/value polarity. A generic audience fallback
            # must not reclassify a denied value as an affirmative target.
            handled_ranges=list(labeled_value_ranges(clause))
            countries=[m for m in re.finditer(audience,clause,re.I)
                if positions[m.start()] not in denied_reader_positions and not any(start<=m.start()<end for start,end in handled_ranges)]
            labels=audience_labels(countries)
            if labels and not {'spain','latam'}.issubset(labels) and re.search(exclusive,clause,re.I) and re.search(r'语言|西语|西班牙语|读者|受众|\b(?:spanish|espanol|idioma|voice|audiencia|publico|lectores)\b',clause) and re.search(r'面向|服务|读者|受众|\b(?:for|para|readers?|audience|audiencia|publico|lectores)\b',clause):
                conflicts.extend(positions[m.start()] for m in countries if not target_negated(clause[max(0,m.start()-120):m.start()]))
            if conflicts:
                n=source_lines[min(conflicts)]
                errors.append({"code":"CONFLICTING_GENERATION_LANGUAGE","line":n,"text":physical_lines[n-1].strip()})
    return errors,warnings


def semantic_subject(profile, checked_documents=()):
    value={"profile":{k:v for k,v in profile.items() if k!='semantic_review'},
           "documents":[{k:r[k] for k in ('id','sha256','role') if k in r} for r in checked_documents]}
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()


def validate_semantic_review(profile, profile_path, subject):
    review=profile.get('semantic_review',{})
    entries=review.get('entries',[review]) if isinstance(review,dict) else []
    for row in entries if isinstance(entries,list) else []:
        if not isinstance(row,dict) or row.get('status')!='pass' or row.get('subject_sha256')!=subject:
            continue
        if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('reviewer','scope')):
            continue
        refs=row.get('evidence')
        if not isinstance(refs,list) or not refs:continue
        try:
            for ref in refs:
                if not isinstance(ref,dict) or not isinstance(ref.get('path'),str):raise ValueError('Evidence path required')
                path=(Path(profile_path).parent/ref['path']).resolve()
                if not path.is_file() or not path.stat().st_size or not path.read_bytes().strip() or digest(path)!=ref.get('sha256'):raise ValueError('Evidence absent or changed')
            return []
        except (OSError,ValueError,TypeError):continue
    return [{"code":"SEMANTIC_REVIEW_REQUIRED","detail":"Actual nonempty current-scope semantic review record/evidence required; field checks do not certify meaning."}]


def check(profile_path, documents=(), mode="plan", document_role="prompt", inline_documents=()):
    profile_path = Path(profile_path).resolve()
    p = load(profile_path)
    errors, warnings = [], []

    def issue(code, detail):
        errors.append({"code": code, "detail": detail})

    if not isinstance(p, dict) or type(p.get("schema_version")) is not int or p.get("schema_version") != 1:
        raise ValueError("Expected localization profile schema_version=1")
    for name in ("language", "setting", "setting_choice"):
        if not isinstance(p.get(name, {}), dict):
            raise ValueError(name + " must be an object")
    for name in ("market_evidence", "research", "uses", "audio_references", "concept_adaptations"):
        rows = p.get(name, [])
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise ValueError(name + " must be an array of objects")
    if not isinstance(p.get("setting_choice", {}).get("market_evidence_ids", []), list):
        raise ValueError("market_evidence_ids must be an array")
    language = p.get("language", {})
    if not isinstance(language, dict) or language.get("profile") != "neutral-spanish":
        issue("LANGUAGE_PROFILE_REQUIRED", "本检查入口只接受明确的neutral-spanish配置；其他语言/旧项目用其对应规则，不隐式套用")
    if language.get("display_name") not in ("国际化西班牙语", "中性西班牙语", "国际化西班牙语（Español internacional / Español neutro）"):
        issue("LANGUAGE_NAME_CONFLICT", "语言名称须对应Español internacional / Español neutro目标，不限于某一地区方言")
    locale = str(language.get("generation_locale") or "")
    if re.fullmatch(r"es[-_](?:[A-Za-z]{2}|\d{3})", locale, re.I) or locale.casefold() == "castilian spanish":
        warnings.append({"code": "VOICE_LOCALE_PARAMETER_REVIEW", "value": locale, "meaning": "保留实际参数，按工具文档、项目发音和双区域理解人工核；不是口音通过或失败的自动结论"})
    if p.get("research_scope") != "spain-and-latin-america":
        issue("RESEARCH_SCOPE_CONFLICT", "当前参考范围兼顾西班牙与拉美；具体故事地区另填，不伪称两边制度相同")

    readers = p.get("target_readers", [])
    if not isinstance(readers, list) or set(readers) != {"spain", "latin-america"}:
        if mode == "production":
            issue("TARGET_READERS_INCOMPLETE", "国际西语本轮目标同时包含西班牙本土与拉美")
        else:
            warnings.append({"code": "TARGET_READERS_PENDING"})
    concepts = p.get("concept_adaptations", [])
    concept_ids = [row.get("id") for row in concepts]
    if any(not i for i in concept_ids) or len(set(concept_ids)) != len(concept_ids):
        issue("CONCEPT_ID_INVALID", "概念条目缺ID或重复")
    for concept in concepts:
        if not concept.get("used_in_current_output"):
            continue
        missing = [key for key in ("source_element", "plot_function", "target_expression", "strategy") if not concept.get(key)]
        notes = concept.get("reader_notes", {})
        if not isinstance(notes, dict) or any(not notes.get(key) for key in ("spain", "latin_america")):
            missing.append("both_reader_notes")
        if concept.get("status") != "adopted":
            missing.append("not_adopted")
        if missing:
            if mode == "production":
                issue("CONCEPT_ADAPTATION_PENDING", {"id": concept.get("id"), "missing": missing})
            else:
                warnings.append({"code": "CONCEPT_ADAPTATION_PENDING", "id": concept.get("id"), "missing": missing})

    setting, choice = p.get("setting", {}), p.get("setting_choice", {})
    missing = [x for x in ("city_or_fictional_prototype", "period", "climate_and_social_context") if not setting.get(x)]
    if not setting.get("country") and not setting.get("city_or_fictional_prototype"):
        missing.append("country_or_fictional_prototype")
    if missing:
        if mode == "production":
            issue("SETTING_UNRESOLVED", missing)
        else:
            warnings.append({"code": "SETTING_PENDING", "fields": missing})
    if not choice.get("basis") or not choice.get("reason"):
        if mode == "production":
            issue("SETTING_CHOICE_BASIS_MISSING", "区分市场证据、用户已锁、剧情原型等依据，并写采用理由")
        else:
            warnings.append({"code": "SETTING_CHOICE_PENDING"})
    if str(setting.get("country", "")).casefold() in ("br", "brazil", "brasil", "巴西") and not setting.get("language_context"):
        if mode == "production":
            issue("BRAZIL_LANGUAGE_CONTEXT_REQUIRED", "真实巴西背景采用西语需要成立的人物/语言语境；视觉研究来自巴西不触发此项")
        else:
            warnings.append({"code": "BRAZIL_LANGUAGE_CONTEXT_PENDING"})

    markets = p.get("market_evidence", [])
    market_ids = [r.get("id") for r in markets]
    if any(not i for i in market_ids) or len(set(market_ids)) != len(market_ids):
        issue("MARKET_SOURCE_ID_INVALID", "来源ID缺失或重复")
    if choice.get("basis") == "market_evidence":
        selected = choice.get("market_evidence_ids", [])
        if not selected or not set(selected).issubset(set(market_ids)):
            issue("MARKET_SELECTION_UNSUPPORTED", "市场选择必须关联本配置中的真实来源条目")
        for r in markets:
            if r.get("id") in selected and any(not r.get(k) for k in ("url", "metric", "period", "coverage", "limits")):
                issue("MARKET_METADATA_MISSING", r.get("id"))
    for r in markets:
        if r.get("claim_type") == "country_audience_ranking" and (r.get("metric") not in ("unique_viewers", "MAU", "DAU") or not r.get("comparable_country_data")):
            issue("UNSUPPORTED_AUDIENCE_RANKING", r.get("id"))
        if r.get("metric") == "paid_installs" and r.get("interpreted_as") in ("paying_viewers", "paying_users"):
            issue("PAID_INSTALLS_NOT_PAYING_USERS", r.get("id"))

    research = p.get("research", [])
    ref_ids = [r.get("id") for r in research]
    if any(not i for i in ref_ids) or len(set(ref_ids)) != len(ref_ids):
        issue("RESEARCH_SOURCE_ID_INVALID", "研究ID缺失或重复，不能字典覆盖")
    refs = {r.get("id"): r for r in research}
    for use in p.get("uses", []):
        r = refs.get(use.get("source_id"))
        if r is None:
            issue("DESIGN_SOURCE_MISSING", use.get("source_id"))
            continue
        missing_evidence = []
        if not use.get("translation"):
            missing_evidence.append("translation")
        if not r.get("url"):
            missing_evidence.append("url")
        if use.get("requires_text") and r.get("text_verification") != "page_text_read":
            missing_evidence.append("full_text_not_read")
        if use.get("requires_image") and r.get("image_review_status") != "VIEWED":
            missing_evidence.append("image_not_viewed")
        if missing_evidence:
            if mode == "production":
                issue("DESIGN_DEPENDENCY_UNVERIFIED", {"id": use.get("source_id"), "missing": missing_evidence})
            else:
                warnings.append({"code": "DESIGN_PENDING", "id": use.get("source_id"), "missing": missing_evidence})

    for a in p.get("audio_references", []):
        if a.get("target_pronunciation_changed") and a.get("compatibility_review") != "verified":
            message = {"code": "AUDIO_COMPATIBILITY_PENDING", "audio": a.get("code"), "meaning": "仅改文字不能证明旧音频发音适用"}
            if mode == "production":
                errors.append(message)
            else:
                warnings.append(message)
        if a.get("file"):
            f = (profile_path.parent / a["file"]).resolve()
            if not f.is_file() or not a.get("sha256") or digest(f) != a.get("sha256"):
                issue("AUDIO_FILE_IDENTITY_MISMATCH", a.get("code"))

    checked_documents = []
    for document in documents:
        f = Path(document).resolve()
        text = f.read_text(encoding="utf-8-sig")
        es, ws = document_findings(text, document_role)
        errors.extend(dict(x, file=str(f)) for x in es)
        warnings.extend(dict(x, file=str(f)) for x in ws)
        checked_documents.append({"id":f.name,"path": str(f), "sha256": digest(f), "role": document_role})
    for row in inline_documents:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or not isinstance(row.get('text'),str):
            raise ValueError('Inline documents require actual id/text')
        role=row.get('role','prompt')
        if role not in ('prompt','source','reference','history'):raise ValueError('Unknown document role')
        es,ws=document_findings(row['text'],role)
        errors.extend(dict(x,document_id=row['id']) for x in es);warnings.extend(dict(x,document_id=row['id']) for x in ws)
        checked_documents.append({'id':row['id'],'sha256':hashlib.sha256(row['text'].encode('utf-8')).hexdigest(),'role':role})
    subject=semantic_subject(p,checked_documents)
    semantic_errors=validate_semantic_review(p,profile_path,subject)
    if mode=='production':errors.extend(semantic_errors)
    else:warnings.extend(semantic_errors)
    return {"status": "NEEDS_FIX" if errors else "PASS", "mode": mode,
            "profile": {"path": str(profile_path), "sha256": digest(profile_path)},
            "checked_documents": checked_documents, "semantic_subject_sha256":subject, "errors": errors, "warnings": warnings,
            "limits": "Only declared configuration, files and explicit instruction conflicts checked. Warnings need contextual review. No automatic proof of semantic equivalence, regional authenticity, image viewing, pronunciation, acting, platform binding or user acceptance."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--mode", choices=("plan", "production"), default="plan")
    parser.add_argument("--document", action="append", default=[])
    parser.add_argument("--document-role", choices=("prompt", "source", "reference", "history"), default="prompt")
    parser.add_argument("--report")
    args = parser.parse_args()
    try:
        result = check(args.profile, args.document, args.mode, args.document_role)
    except (OSError, ValueError, TypeError, KeyError) as e:
        result = {"status": "NEEDS_FIX", "errors": [{"code": "INVALID_INPUT", "detail": str(e)}], "warnings": []}
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.report:
        try:
            target=Path(args.report).resolve()
            parents=list(Path(__file__).resolve().parents)
            roots=[parents[1]]+([parents[3]] if len(parents)>3 else [])
            if any((r/'SKILL.md').exists() and (target==r or r in target.parents) for r in roots):
                raise ValueError('Report output must be outside the installed package/module')
            if target.exists():raise ValueError('Report must be a new file, never an input or existing output')
            with target.open('x',encoding='utf-8') as stream:stream.write(output+'\n')
        except (OSError,ValueError) as exc:
            result={'status':'NEEDS_FIX','errors':[{'code':'REPORT_OUTPUT_UNSAFE','detail':str(exc)}],'warnings':[]}
            output=json.dumps(result,ensure_ascii=False,indent=2)
    print(output)
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
