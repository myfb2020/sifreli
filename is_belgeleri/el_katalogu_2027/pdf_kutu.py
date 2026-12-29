"""Ham PDF → matbaa PDF'i (TrimBox / BleedBox) + ekran PDF'i (kesilmiş, küçük). python pdf_kutu.py HAM"""
import sys, fitz
mm = 72/25.4; d = fitz.open(sys.argv[1]); print(len(d), [round(x/mm, 1) for x in d[0].rect[2:]])
for p in d:
    r = p.rect; k = fitz.Rect(3*mm, 3*mm, r.width-3*mm, r.height-3*mm); p.set_bleedbox(r); p.set_trimbox(k)
d.set_metadata({"title": "Bienna Fur El Kataloğu 2027", "author": "Bienna Fur"}); d.save("Bienna_Fur_El_Katalogu_2027_MATBAA.pdf", garbage=4, deflate=True)
o = fitz.open()
for p in d:
    x = p.get_pixmap(dpi=130, clip=p.trimbox); n = o.new_page(width=210*mm, height=150*mm); n.insert_image(n.rect, stream=x.tobytes("jpg", jpg_quality=82))
o.save("Bienna_Fur_El_Katalogu_2027_ekran.pdf", garbage=4, deflate=True)
