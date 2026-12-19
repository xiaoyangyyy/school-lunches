# 学校午餐

每一行是一道已经公布的菜。`quote` 必须是抓下来的页面或接口原文里的一段，对不上的不写入。页面没写的字段留空。

发布表是 `data/lunches.csv.gz` 和 `data/lunches.jsonl.gz`。解开后是同一张表：2,364,300 行，5,805 个学校、食堂或公布分组，16 个国家。另有 354 行坐标落在已用的国家范围之外，国家留空。

| 国家 | 行数 |
| --- | ---: |
| Brazil | 969,004 |
| Sweden | 722,425 |
| Czech Republic | 167,784 |
| France | 164,612 |
| Luxembourg | 156,645 |
| Germany | 52,444 |
| Italy | 46,300 |
| Japan | 35,398 |
| Finland | 23,764 |
| Slovakia | 13,185 |
| Austria | 9,248 |
| Norway | 2,643 |
| Switzerland | 484 |
| United States | 5 |
| United Kingdom | 4 |
| Spain | 1 |

大头来自圣保罗市教育局按月公布的学校餐单、瑞典 Skolmaten、捷克和斯洛伐克 strava.cz、法国市政和奥克西塔尼高中菜单、OpenMensa、罗马市政菜单日历、日本 BODIK 上市政给食 CSV、芬兰 Jamix 和 Matilda，以及挪威 Matilda 市政厨房。美国、英国、西班牙只保留了学校或市政自己页面上的少量核对行。美国没有下载 Nutrislice 这类现成午餐平台。

圣保罗按学校类型和年龄段公布，不是一校一行。罗马按学段公布。挪威这批是市政厨房，其中有的厨房同时公布养老和送餐菜单。

`meal` 按来源原文填写。捷克食堂会把汤、主菜、点心、饮料分开公布。

斯洛伐克有些学校用的是同一套订餐系统。校名或城市能看出是斯洛伐克的，国家写成 Slovakia。

## 复现

抓取脚本在仓库里。合并表写在本机的 `E:\school-lunches-data`，发布时再压成上面两个 gzip 文件。

```
python crawl_strava.py
python crawl_jamix.py
python crawl_skolmaten.py
python crawl_skolmaten_more.py
python crawl_openmensa.py
python crawl_france.py
python crawl_saopaulo.py
python crawl_rome.py
python crawl_matilda.py
python crawl_occitanie.py
python crawl_japan.py
python merge_lunches.py
```

菜单以厨房当天公布的为准，页面自己也常写可能会改菜。
