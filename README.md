# ParkLab Korea (파크랩 한국)

데이터, 과학, 보호지역을 위한 열린 공동체. 2021년에 시작한 비영리 교육 이니셔티브 파크랩(ParkLab)의 한국 사이트입니다.

- 사이트: https://parklabkr.org/ (한국어, 스페인어, 영어)
- 자매 지부: [ParkLab DR](https://parklabdr.org/) (도미니카공화국). 이 저장소는 [osgeokr/parklab-dr](https://github.com/osgeokr/parklab-dr)에서 출발했습니다.

## 구조: 공통 틀과 지부 내용

디자인과 기능(공통 틀)을 지부마다 다른 글과 사진(지부 내용)과 나누어 두었습니다. 새 지부는 내용만 바꾸면 되고, 틀을 고치면 모든 지부가 함께 좋아집니다.

| 위치 | 무엇 | 누가 고치나 |
|---|---|---|
| `chapter.json` | 지부 설정: 이름, 주소, 언어 목록, 국기 | 지부 |
| `content/site.json` | 홈 화면의 글과 사진 경로 (언어별) | 지부 |
| `content/posts/`, `guides/`, `tools/` | 소식, 안내서, 도구 (파일 하나가 글 하나) | 지부 |
| `img/` | 사진과 로고 | 지부 |
| `engine/` | 공통 틀: `template.html`(디자인), `ui.json`(메뉴와 버튼 문구), `build_site.py`(생성기), `photos.py`(사진 도구) | 공통 |
| `index.html`, `news/`, `guides/`, `sitemap.xml`, `robots.txt` | 생성된 파일. 직접 고치지 않습니다 | 생성기 |

## 내용을 고치는 방법

1. `content/site.json`을 고칩니다. 문장마다 `ko`, `es`, `en`을 적습니다. 빠진 언어는 한국어가 대신 나옵니다.
2. `engine` 폴더에서 `python build_site.py`를 실행합니다. `index.html`이 다시 만들어집니다.
3. `index.html`을 브라우저로 열어 확인한 뒤 올립니다.

`"todo"`로 적은 메모는 사이트에 나오지 않고, 생성할 때 확인 목록으로 출력됩니다.

홈 화면의 선택 영역은 `site.json`에 항목이 있을 때만 나타납니다.

| 항목 | 영역 | 쓰는 법 |
|---|---|---|
| `history` | 걸어온 길 (연혁) | `{"y": "2021", "t": 제목, "s": 설명}`을 연도순으로 |
| `facts` | 함께 한 것 | `{"k": 이름, "v": 설명}` 카드. `{"h": 묶음 제목, "s": 한 줄 설명}`을 사이에 넣으면 묶음이 나뉩니다 |
| `work_layout`, `work_more` | 함께 한 것의 모양 | `"work_layout": "row"`는 카드를 한 줄로 놓습니다. `"work_more": {"href": "workshops", "t": 문구}`는 제목 아래에 링크를 답니다 |
| `people` | 사람들 | `"role"`을 적으면 이름 위에 역할 표시가 붙습니다 |
| `contributors` | 컨트리뷰터 | `{"name": 이름, "org": 소속}`. 본인 확인을 받은 명단만 올립니다 |
| `partners` | 함께하는 기관 | `{"img": 로고, "url": 주소, "name": 이름}`. `img`가 없으면 이름이 글자로 나옵니다. `{"h": 묶음 제목}`을 사이에 넣으면 묶음이 나뉩니다. `"partners_note"`는 제목 아래에 한 줄 설명을 답니다. 칸 모양은 `"partners_shape"`로 고릅니다: 적지 않으면 정사각형 칸에 여백을 둔 정사각형 로고, `"fit"`은 정사각형 칸에 로고를 제 모양대로 넣고 `"wide": true`를 붙인 가로로 긴 로고만 두 칸을 차지, `"wide"`는 모든 칸을 가로로 넓게, `"strip"`은 로고가 한 줄로 천천히 흘러가는 띠(기관이 많을 때 자리를 적게 차지합니다. 마우스를 올리면 멈춥니다). 칸으로 놓을 때는 큰 화면에서 한 줄에 9칸(넓은 칸은 6칸)까지 놓고, 그보다 많으면 줄마다 고르게 나눕니다 |

## 사진을 넣는 방법

원본 사진을 자리별 폴더에 담아 두면 사진 도구가 크기와 용량을 맞추고, 사진 속 촬영 위치와 시간 정보를 지운 뒤 사이트에 연결합니다. 원본은 저장소에 올리지 않습니다.

```
python photos.py --init 사진폴더     # 자리별 하위 폴더 만들기 (처음 한 번)
python photos.py 사진폴더            # 사진을 사이트에 반영
python build_site.py
```

| 폴더 | 자리 | 장수 |
|---|---|---|
| `1_hero` | 첫 화면 큰 사진 | 4~6장, 가로 |
| `2_strip` | 흘러가는 사진 띠 | 10장 안팎, 가로 |
| `3_about` | 소개 글 옆 | 1장, 가로 |
| `4_activities/<활동 id …>` | 활동별 사진 | 4장씩, 가로 |
| `5_people` | 프로필 (파일 이름 = 사람 key) | 사람마다 1장 |
| `6_partners` | 기관 로고. 파일 이름은 영문과 숫자로 짓습니다 (`pnu.png`처럼). 로고를 써도 되는지는 기관마다 확인합니다 | 필요한 만큼 |
| `7_share` | 링크 공유 미리보기 대표 사진 (미리보기 모양이 `photo`일 때만) | 1장, 가로 |
| `8_logo` | 지부 로고 (`logo.png`, `mark.png`) | 선택 |

사진이 아직 없는 자리는 `python photos.py --placeholders`가 자리 표시 그림으로 채웁니다.

## 링크를 공유했을 때 나오는 미리보기

카카오톡이나 메신저에 주소를 붙이면 나오는 그림(`img/og.jpg`)과 글은 `content/site.json`의 `meta`에서 정합니다.

| 항목 | 무엇 |
|---|---|
| `share_description` | 미리보기 카드의 설명 글. 없으면 `description`을 씁니다. 카드 제목은 `title`입니다 |
| `og_style` | 그림의 모양. `"logo"`는 브랜드 색 바탕에 지부 로고, `"logo-light"`는 밝은 바탕에 로고, `"photo"`는 대표 사진을 가득 채웁니다. 적지 않으면 대표 사진이 있을 때 `photo`, 없을 때 `logo`입니다 |
| `og_label`, `og_headline`, `og_sub` | 그림 안의 작은 이름표, 큰 글, 아랫줄 |
| `og_photo_y` | `photo`일 때 사진을 위아래 어디에 맞출지 (0 = 위, 1 = 아래, 기본 0.3) |

`photo`는 `7_share` 폴더의 사진을 씁니다. 사람 얼굴이 크게 나오는 사진은 받는 사람이 부담스러워할 수 있으니, 그럴 때는 `logo`를 씁니다. 글이나 모양을 바꾼 뒤 `python build_site.py --og`를 실행하면 그림을 다시 그립니다. 메신저는 한 번 가져온 미리보기를 한동안 기억하므로, 바꾼 것이 바로 보이지 않을 수 있습니다.

## 소식과 안내서를 올리는 방법

날짜가 중요한 소식(행사, 출시, 보도)은 `content/posts/AAAA-MM-DD-주제.json`, 두고 읽는 실습 안내서는 `content/guides/주제.json`으로 추가하고 `python build_site.py`를 실행합니다. 글마다 언어별 페이지와 공유용 이미지(1200 × 630, 1080 × 1080)가 만들어집니다. 항목과 본문 쓰는 법은 `engine/build_site.py` 맨 위에 있습니다.

기본 언어(한국어) 페이지는 `/news/<slug>/`, 다른 언어는 `/news/<slug>/es/`처럼 언어 코드가 붙습니다. 어떤 언어를 빼고 쓰면 그 언어 페이지는 만들어지지 않습니다.

표지 사진(`cover`)은 적지 않아도 됩니다. 사진이 없으면 글에는 그림이 나오지 않고, 공유용 이미지는 지부 색 바탕에 제목만 넣어 그립니다. 제목이나 표지를 바꾼 뒤에는 `python build_site.py --cards`로 공유용 이미지를 다시 그립니다.

글 아래 공유하기에는 링크 복사와 SNS 버튼 말고 두 가지가 더 있습니다. 휴대전화에서는 기기의 공유 창을 여는 버튼이 나와 카카오톡 같은 앱으로 바로 보낼 수 있고, 인스타그램 버튼은 정사각형 공유용 이미지를 저장합니다.

## 미리보기가 나오는 짧은 주소

카카오톡은 구글 설문 주소를 붙여도 미리보기 카드를 보여 주지 않습니다. `content/site.json`의 `shortcuts`에 `{"path": "apply", "url": 설문 주소, "t": 제목, "s": 설명, "tag": 꼬리표}`를 적으면 `parklabkr.org/apply/` 같은 짧은 주소가 생깁니다. 이 주소를 붙이면 제목과 그림이 든 카드가 나오고, 누르면 바로 설문으로 넘어갑니다.

## 다음 일정에 신청 링크 달기

`content/site.json`의 `workshops`에서 `"status": "next"`인 항목이 활동 화면의 다음 일정으로 나옵니다. 여기에 `"signup": {"url": 주소}`를 적으면 신청 상자와 버튼이 생깁니다. `t`(제목), `s`(설명), `btn`(버튼 문구)을 함께 적으면 그 문구가 쓰입니다.

## 새 지부나 새 언어를 추가할 때

- 새 지부: 이 저장소를 복사한 뒤 `chapter.json`, `content/`, `img/`만 바꿉니다. `engine/`은 그대로 둡니다.
- 새 언어: `chapter.json`의 `langs`에 언어 코드를 더하고, `engine/ui.json`과 `content/site.json`의 문장에 그 언어를 적습니다. `langs`의 첫 번째가 기본 언어입니다.
- 도메인 연결: 도메인을 등록한 뒤 `chapter.json`의 `"cname"`을 `true`로 바꾸고 다시 생성하면 `CNAME` 파일이 만들어집니다.

필요 환경: Python 3.9 이상, Pillow, Noto Sans CJK 글꼴(`PARKLAB_FONTS` = 글꼴 폴더).

---

**Español.** Sitio de ParkLab Corea en coreano, español e inglés. El diseño y las funciones (`engine/`) están separados del contenido de cada capítulo (`chapter.json`, `content/`, `img/`). Para actualizar el sitio, edite `content/site.json` y ejecute `python build_site.py` en la carpeta `engine`.

**English.** The ParkLab Korea site in Korean, Spanish and English. Design and behaviour (`engine/`) are kept apart from each chapter's content (`chapter.json`, `content/`, `img/`). To update the site, edit `content/site.json` and run `python build_site.py` in the `engine` folder.
