## Planlayici kosullari (100 eslestirilmis bolum; tohum 600000+, kalinlik 2/3/5/7/10 mm, kutu+disk, gurultulu derinlik + ogrenilmis izleyici + kapali cevrim)

| kosul | basari | ilk strateji = oracle referansi | karar gecikmesi (medyan, s) | fallback | yeniden planlama/bolum |
|---|---|---|---|---|---|
| best | 95/100 = 95% | 100% | - | - | - |
| fixed_frac_f0.5 | 93/100 = 93% | - | - | - | - |
| fixed_shallow | 92/100 = 92% | 40% | - | - | - |
| rule | 96/100 = 96% | 90% | 0.0 | 0 | 0.07 |
| rule_frac | 89/100 = 89% | - | 0.0 | 0 | 0.12 |
| vlm_frac_gemma3-latest | 89/100 = 89% | - | 30.5 | 0 | 0.12 |
| vlm_frac_noimg_gemma3-latest | 91/100 = 91% | - | 8.3 | 0 | 0.11 |
| vlm_frac_qwen2.5vl-3b | 90/100 = 90% | - | 37.6 | 0 | 0.12 |
| vlm_gemma3-latest | 91/100 = 91% | 60% | 31.3 | 0 | 0.12 |
| vlm_noimg_gemma3-latest | 92/100 = 92% | 55% | 9.0 | 0 | 0.10 |
| vlm_qwen2.5vl-3b | 91/100 = 91% | 60% | 38.2 | 1 | 0.12 |

### Hucre bazinda basari

| hucre | fixed_shallow | rule | fixed_frac_f0.5 | rule_frac | vlm_gemma3-latest | vlm_frac_gemma3-latest |
|---|---|---|---|---|---|---|
| box 2 mm | 8/10 | 10/10 | 7/10 | 7/10 | 7/10 | 7/10 |
| box 3 mm | 8/10 | 9/10 | 9/10 | 8/10 | 10/10 | 8/10 |
| box 5 mm | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| box 7 mm | 10/10 | 10/10 | 10/10 | 10/10 | 9/10 | 9/10 |
| box 10 mm | 9/10 | 9/10 | 9/10 | 7/10 | 7/10 | 7/10 |
| disk 2 mm | 9/10 | 8/10 | 9/10 | 8/10 | 8/10 | 8/10 |
| disk 3 mm | 9/10 | 10/10 | 9/10 | 9/10 | 10/10 | 10/10 |
| disk 5 mm | 9/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| disk 7 mm | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |
| disk 10 mm | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 | 10/10 |

### McNemar (kural karsisinda; yalniz-kural-basarili / yalniz-diger-basarili, iki yanli kesin p)

- rule vs best: 2 / 1, p=1.000
- rule vs fixed_frac_f0.5: 5 / 2, p=0.453
- rule vs fixed_shallow: 5 / 1, p=0.219
- rule vs rule_frac: 7 / 0, p=0.016
- rule vs vlm_frac_gemma3-latest: 7 / 0, p=0.016
- rule vs vlm_frac_noimg_gemma3-latest: 5 / 0, p=0.062
- rule vs vlm_frac_qwen2.5vl-3b: 6 / 0, p=0.031
- rule vs vlm_gemma3-latest: 6 / 1, p=0.125
- rule vs vlm_noimg_gemma3-latest: 4 / 0, p=0.125
- rule vs vlm_qwen2.5vl-3b: 6 / 1, p=0.125

### Basarisizlik nedenleri

- best: {'fail:no_contact_budget': 1, 'None': 2, 'fail:push_verify_failed': 1, 'safety:robot_table_force': 1}
- fixed_frac_f0.5: {'fail:no_contact_budget': 1, 'safety:robot_table_force': 2, 'fail:push_verify_failed': 1, 'None': 2, 'fail:push': 1}
- fixed_shallow: {'fail:no_contact_budget': 1, 'safety:robot_table_force': 4, 'None': 2, 'fail:push_verify_failed': 1}
- rule: {'fail:push': 1, 'safety:robot_table_force': 3}
- rule_frac: {'fail:no_contact_budget': 1, 'fail:push': 1, 'None': 3, 'safety:robot_table_force': 3, 'fail:push_verify_failed': 2, 'fail:push_timeout': 1}
- vlm_frac_gemma3-latest: {'fail:no_contact_budget': 1, 'fail:push_timeout': 3, 'None': 3, 'fail:push_verify_failed': 2, 'safety:robot_table_force': 2}
- vlm_frac_noimg_gemma3-latest: {'fail:no_contact_budget': 1, 'fail:push': 1, 'None': 3, 'fail:push_verify_failed': 1, 'safety:robot_table_force': 2, 'fail:push_timeout': 1}
- vlm_frac_qwen2.5vl-3b: {'fail:no_contact_budget': 1, 'fail:push': 1, 'None': 3, 'fail:push_timeout': 2, 'fail:push_verify_failed': 1, 'safety:robot_table_force': 2}
- vlm_gemma3-latest: {'fail:no_contact_budget': 1, 'fail:push_timeout': 3, 'None': 3, 'safety:robot_table_force': 2}
- vlm_noimg_gemma3-latest: {'fail:no_contact_budget': 1, 'fail:push_timeout': 3, 'fail:push_verify_failed': 1, 'None': 1, 'safety:robot_table_force': 2}
- vlm_qwen2.5vl-3b: {'fail:no_contact_budget': 1, 'fail:push_timeout': 3, 'None': 3, 'safety:robot_table_force': 2}
