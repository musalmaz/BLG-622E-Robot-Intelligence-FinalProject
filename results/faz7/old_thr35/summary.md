## Planlayici kosullari (100 eslestirilmis bolum; tohum 600000+, kalinlik 2/3/5/7/10 mm, kutu+disk, gurultulu derinlik + ogrenilmis izleyici + kapali cevrim)

| kosul | basari | ilk strateji = oracle referansi | karar gecikmesi (medyan, s) | fallback | yeniden planlama/bolum |
|---|---|---|---|---|---|
| best | 78/100 = 78% | 100% | - | - | - |
| fixed_frac_f0.5 | 78/100 = 78% | - | - | - | - |
| fixed_shallow | 79/100 = 79% | 40% | - | - | - |
| rule | 79/100 = 79% | 90% | 0.0 | 0 | 0.22 |
| rule_frac | 74/100 = 74% | - | 0.0 | 0 | 0.26 |
| vlm_frac_gemma3-latest | 73/100 = 73% | - | 30.5 | 2 | 0.27 |
| vlm_frac_noimg_gemma3-latest | 74/100 = 74% | - | 8.3 | 0 | 0.26 |
| vlm_frac_qwen2.5vl-3b | 73/100 = 73% | - | 37.6 | 1 | 0.27 |
| vlm_gemma3-latest | 73/100 = 73% | 60% | 31.1 | 0 | 0.27 |
| vlm_noimg_gemma3-latest | 75/100 = 75% | 55% | 8.7 | 0 | 0.25 |
| vlm_qwen2.5vl-3b | 73/100 = 73% | 60% | 36.6 | 1 | 0.27 |

### Hucre bazinda basari

| hucre | fixed_shallow | rule | fixed_frac_f0.5 | rule_frac | vlm_gemma3-latest | vlm_frac_gemma3-latest |
|---|---|---|---|---|---|---|
| box 2 mm | 8/10 | 10/10 | 7/10 | 7/10 | 7/10 | 7/10 |
| box 3 mm | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 | 0/10 |
| box 5 mm | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| box 7 mm | 10/10 | 10/10 | 10/10 | 10/10 | 9/10 | 9/10 |
| box 10 mm | 9/10 | 9/10 | 9/10 | 7/10 | 7/10 | 7/10 |
| disk 2 mm | 9/10 | 8/10 | 9/10 | 8/10 | 8/10 | 8/10 |
| disk 3 mm | 4/10 | 2/10 | 3/10 | 2/10 | 2/10 | 2/10 |
| disk 5 mm | 9/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| disk 7 mm | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| disk 10 mm | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

### McNemar (kural karsisinda; yalniz-kural-basarili / yalniz-diger-basarili, iki yanli kesin p)

- rule vs best: 3 / 2, p=1.000
- rule vs fixed_frac_f0.5: 5 / 4, p=1.000
- rule vs fixed_shallow: 3 / 3, p=1.000
- rule vs rule_frac: 5 / 0, p=0.062
- rule vs vlm_frac_gemma3-latest: 6 / 0, p=0.031
- rule vs vlm_frac_noimg_gemma3-latest: 5 / 0, p=0.062
- rule vs vlm_frac_qwen2.5vl-3b: 6 / 0, p=0.031
- rule vs vlm_gemma3-latest: 6 / 0, p=0.031
- rule vs vlm_noimg_gemma3-latest: 4 / 0, p=0.125
- rule vs vlm_qwen2.5vl-3b: 6 / 0, p=0.031

### Basarisizlik nedenleri

- best: {'fail:no_contact_budget': 7, 'None': 9, 'fail:push_timeout': 3, 'fail:push': 2, 'safety:robot_table_force': 1}
- fixed_frac_f0.5: {'fail:no_contact_budget': 6, 'None': 10, 'fail:push_timeout': 2, 'fail:push': 3, 'safety:robot_table_force': 1}
- fixed_shallow: {'fail:no_contact_budget': 5, 'None': 11, 'fail:push_timeout': 2, 'safety:robot_table_force': 2, 'fail:push': 1}
- rule: {'fail:no_contact_budget': 6, 'fail:push_timeout': 11, 'None': 1, 'fail:push': 1, 'safety:robot_table_force': 2}
- rule_frac: {'fail:no_contact_budget': 8, 'fail:push_timeout': 11, 'None': 4, 'fail:push': 1, 'safety:robot_table_force': 2}
- vlm_frac_gemma3-latest: {'fail:no_contact_budget': 8, 'fail:push_timeout': 12, 'None': 4, 'fail:push_verify_failed': 1, 'safety:robot_table_force': 2}
- vlm_frac_noimg_gemma3-latest: {'fail:no_contact_budget': 8, 'fail:push_timeout': 11, 'None': 4, 'fail:push': 1, 'safety:robot_table_force': 2}
- vlm_frac_qwen2.5vl-3b: {'fail:no_contact_budget': 9, 'fail:push_timeout': 11, 'None': 4, 'fail:push': 1, 'safety:robot_table_force': 2}
- vlm_gemma3-latest: {'fail:no_contact_budget': 9, 'fail:push_timeout': 12, 'None': 4, 'safety:robot_table_force': 2}
- vlm_noimg_gemma3-latest: {'fail:no_contact_budget': 8, 'fail:push_timeout': 12, 'fail:push': 1, 'None': 2, 'safety:robot_table_force': 2}
- vlm_qwen2.5vl-3b: {'fail:no_contact_budget': 9, 'fail:push_timeout': 12, 'None': 4, 'safety:robot_table_force': 2}
