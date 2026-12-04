# _build: noticias y herramientas de parklabdr.org / 소식과 도구 생성기

- `posts/*.json`: una noticia por archivo / 소식 1건당 파일 1개
- `guides/*.json`: una guía por archivo (mismos campos que una noticia; el slug no lleva fecha) / 안내서 1건당 파일 1개 (항목은 소식과 같고 slug에 날짜를 넣지 않음)
- `tools/*.json`: una herramienta por archivo / 도구 1개당 파일 1개
- `src/`: imágenes de portada; `src/<slug>/`: figuras del cuerpo / 표지 원본 이미지, `src/<slug>/`는 본문 그림
- `build_site.py`: genera páginas, imágenes para compartir, lista en index.html y sitemap.xml / 페이지, 공유 이미지, 목록, 사이트맵 생성

Campos de una noticia / 소식 항목:
`slug` (AAAA-MM-DD-tema), `date`, `tag`, `cover` (ruta en src/), `es` y `ko` con `t` (título), `s` (resumen), `body` (párrafos; "- " lista, "## " subtítulo, "![pie](archivo)" figura desde `src/<slug>/`, "| a | b |" tabla, "``` " código), `links` (url, es, ko).

Requisitos / 필요 환경: Python 3.12+, Pillow, fuentes Noto Sans CJK (`PARKLAB_FONTS` = carpeta de las fuentes).

Las tarjetas para compartir que ya existen no se vuelven a dibujar; use `python build_site.py --cards` después de cambiar un título, etiqueta o portada. / 이미 있는 공유 이미지는 다시 그리지 않음. 제목, 태그, 표지를 바꾼 뒤에는 `python build_site.py --cards`
