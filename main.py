from typing import Optional, List
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import Response
from pydantic import BaseModel, Field
from datetime import datetime
import hashlib
import hmac
import threading
from functools import wraps
import secrets
import json
import os
import uvicorn

from PIL import Image, ImageDraw, ImageFont

app = FastAPI(title="Решето Сундарама")
blokirovka = threading.RLock()

def posledovatelno(funkciya):
    @wraps(funkciya)
    def obolochka(*args, **kwargs):
        with blokirovka:
            return funkciya(*args, **kwargs)
    return obolochka

papka_proekta = os.path.dirname(os.path.abspath(__file__))
papka_izobrazheniy = os.path.join(papka_proekta, "images")


class Hranilishe:
    def __init__(self, filename):
        self.filename = os.path.join(papka_proekta, filename)

    def zagryzka(self):
        if not os.path.exists(self.filename):
            return []
        with open(self.filename, 'r', encoding='utf-8') as fail:
            content = fail.read().strip()
            if not content:
                return []
            return json.loads(content)

    def sohran(self, dannye):
        papka = os.path.dirname(self.filename)
        if papka:
            os.makedirs(papka, exist_ok=True)
        vremennyi = self.filename + '.tmp'
        with open(vremennyi, 'w', encoding='utf-8') as fail:
            json.dump(dannye, fail, ensure_ascii=False, indent=4)
        os.replace(vremennyi, self.filename)


class IstoriyaHranilishe(Hranilishe):
    def novyj_id(self, istoriya):
        return max((zapis["id"] for zapis in istoriya), default=0) + 1


class Podpis:
    srok_minut = 5

    def __init__(self, user_hran):
        self.user_hran = user_hran

    def podpis(self, parametry, vremya, api_key):
        stroka = "".join("" if p is None else str(p) for p in parametry) + str(vremya) + api_key
        return hashlib.md5(stroka.encode()).hexdigest()

    def verifik(self, token: str, vremya: str, parametry):
        try:
            metka = int(vremya) / 1000
        except (TypeError, ValueError, OverflowError):
            return None
        if abs(datetime.now().timestamp() - metka) > self.srok_minut * 60:
            return None
        polzovateli = self.user_hran.zagryzka()
        for polzovatel in polzovateli:
            if hmac.compare_digest(self.podpis(parametry, vremya, polzovatel["api_key"]), token):
                return polzovatel
        return None


class ReshetoSundarama:
    @staticmethod
    def prostye_do_n(n: int):
        """Возвращает список простых чисел до N включительно."""
        if n < 2:
            return []

        razmer = (n - 1) // 2
        resheto = [True] * (razmer + 1)

        for i in range(1, razmer + 1):
            j = i
            while i + j + 2 * i * j <= razmer:
                resheto[i + j + 2 * i * j] = False
                j += 1

        primes = [2] + [2 * i + 1 for i in range(1, razmer + 1) if resheto[i]]
        return [p for p in primes if p <= n]


    @staticmethod
    def sozdat_risunok(id_polzovatelya: int, n: int, primes: list):
        os.makedirs(papka_izobrazheniy, exist_ok=True)

        chisla = list(range(1, n + 1))
        stolbcy = 5
        razmer_yacheyki = 50
        stroki = (len(chisla) + stolbcy - 1) // stolbcy

        shirina = max(340, stolbcy * razmer_yacheyki + 20)
        vysota = stroki * razmer_yacheyki + 60

        risunok = Image.new('RGB', (shirina, vysota), 'white')
        holst = ImageDraw.Draw(risunok)

        try:
            font = ImageFont.truetype("arial.ttf", 20)
            shrift_zagolovka = ImageFont.truetype("arial.ttf", 24)
        except OSError:
            font = ImageFont.truetype("DejaVuSans.ttf", 20)
            shrift_zagolovka = ImageFont.truetype("DejaVuSans.ttf", 24)

        holst.text((10, 10), f"Решето Сундарама, N={n}", fill='black', font=shrift_zagolovka)

        mnozhestvo_prostyh = set(primes)
        otstup = 50

        for i, chislo in enumerate(chisla):
            stroka = i // stolbcy
            stolbec = i % stolbcy
            x = 10 + stolbec * razmer_yacheyki
            y = otstup + stroka * razmer_yacheyki

            holst.rectangle([x, y, x + razmer_yacheyki, y + razmer_yacheyki], outline="gray")

            text = str(chislo)
            granicy = holst.textbbox((0, 0), text, font=font)
            shirina_teksta = granicy[2] - granicy[0]
            vysota_teksta = granicy[3] - granicy[1]

            x_teksta = x + (razmer_yacheyki - shirina_teksta) / 2
            y_teksta = y + (razmer_yacheyki - vysota_teksta) / 2 - 4

            if chislo in mnozhestvo_prostyh:
                holst.rectangle([x + 1, y + 1, x + razmer_yacheyki - 1, y + razmer_yacheyki - 1], fill="#d4f4dd")
                holst.text((x_teksta, y_teksta), text, fill='black', font=font)
            else:
                holst.text((x_teksta, y_teksta), text, fill='gray', font=font)
                holst.line([x + 5, y + 5, x + razmer_yacheyki - 5, y + razmer_yacheyki - 5], fill="red", width=2)
                holst.line([x + razmer_yacheyki - 5, y + 5, x + 5, y + razmer_yacheyki - 5], fill="red", width=2)

        filename = f"user{id_polzovatelya}_N{n}_{secrets.token_hex(12)}.png"
        path = os.path.join(papka_izobrazheniy, filename)
        risunok.save(path)
        return filename

user_hran = Hranilishe("user.json")
istoriya_hran = IstoriyaHranilishe("histor.json")
podpis_servis = Podpis(user_hran)


class ZaprosRegistracii(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=6, max_length=128)


class ZaprosAvtorizacii(BaseModel):
    username: str
    password: str


class SmenaParolya(BaseModel):
    old_password: str
    new_password: str


class ZaprosGeneracii(BaseModel):
    n: int = Field(..., strict=True, ge=1, le=50, description="Натуральное число от 1 до 50")


class ObnovlenieIstorii(BaseModel):
    n: Optional[int] = Field(None, strict=True, ge=1, le=50)



@app.post("/register")
@posledovatelno
def registraciya(dannye: ZaprosRegistracii):
    if not dannye.username.strip():
        raise HTTPException(status_code=400, detail="пустое имя пользователя")
    polzovateli = user_hran.zagryzka()
    for polzovatel in polzovateli:
        if polzovatel["username"] == dannye.username:
            raise HTTPException(status_code=400, detail="пользователь существует")
    id_polzovatelya = max((polz["id"] for polz in polzovateli), default=0) + 1
    api_key = secrets.token_hex(16)

    novyj_polzovatel = {
        "id": id_polzovatelya,
        "username": dannye.username,
        "password_hash": hashlib.sha256(dannye.password.encode()).hexdigest(),
        "api_key": api_key
    }
    polzovateli.append(novyj_polzovatel)
    user_hran.sohran(polzovateli)

    return {"status": 200, "message": "регистрация прошла успешно", "api_key": api_key}


@app.post("/auto")
@posledovatelno
def autorizaciya(dannye: ZaprosAvtorizacii):
    polzovateli = user_hran.zagryzka()
    polzovatel = None
    for polz in polzovateli:
        if polz["username"] == dannye.username:
            polzovatel = polz
            break
    if not polzovatel:
        raise HTTPException(status_code=404, detail="пользователя нет")

    hesh_parolya = hashlib.sha256(dannye.password.encode()).hexdigest()
    if polzovatel["password_hash"] != hesh_parolya:
        raise HTTPException(status_code=401, detail="неверный пароль")

    novyj_kluch = secrets.token_hex(16)
    polzovatel["api_key"] = novyj_kluch
    user_hran.sohran(polzovateli)

    return {"status": 200, "message": "успешная авторизация", "api_key": novyj_kluch}


@app.patch("/password")
@posledovatelno
def smena_parola(dannye: SmenaParolya, token: str = Header(...), vremya: str = Header(...)):
    parametry = [dannye.old_password, dannye.new_password]
    polzovatel = podpis_servis.verifik(token, vremya, parametry)
    if not polzovatel:
        raise HTTPException(status_code=401, detail="подпись не действительна")

    staryj_hesh = hashlib.sha256(dannye.old_password.encode()).hexdigest()
    if polzovatel["password_hash"] != staryj_hesh:
        raise HTTPException(status_code=401, detail="неверный старый пароль")

    if not 6 <= len(dannye.new_password) <= 128:
        raise HTTPException(status_code=400, detail="новый пароль должен содержать от 6 до 128 символов")

    polzovateli = user_hran.zagryzka()
    for polz in polzovateli:
        if polz["id"] == polzovatel["id"]:
            polz["password_hash"] = hashlib.sha256(dannye.new_password.encode()).hexdigest()
            break
    user_hran.sohran(polzovateli)

    return {"status": 200, "message": "пароль изменен"}


@app.get("/me")
@posledovatelno
def poluchit_polzovatelya(token: str = Header(...), vremya: str = Header(...)):
    polzovatel = podpis_servis.verifik(token, vremya, [])
    if not polzovatel:
        raise HTTPException(status_code=401, detail="подпись не действительна")

    return {"status": 200, "id": polzovatel["id"], "username": polzovatel["username"]}


@app.post("/generate")
@posledovatelno
def generaciya(dannye: ZaprosGeneracii, token: str = Header(...), vremya: str = Header(...)):
    parametry = [dannye.n]
    polzovatel = podpis_servis.verifik(token, vremya, parametry)
    if not polzovatel:
        raise HTTPException(status_code=401, detail="подпись не действительна")

    n = dannye.n
    primes = ReshetoSundarama.prostye_do_n(n)
    imya_risunka = ReshetoSundarama.sozdat_risunok(polzovatel["id"], n, primes)

    istoriya = istoriya_hran.zagryzka()
    zapis = {
        "id": istoriya_hran.novyj_id(istoriya),
        "user_id": polzovatel["id"],
        "n": n,
        "primes": primes,
        "image_filename": imya_risunka,
        "vremya": datetime.now().isoformat()
    }
    istoriya.append(zapis)
    istoriya_hran.sohran(istoriya)

    return {
        "status": 200,
        "n": n,
        "primes": primes,
        "image_url": f"/images/{imya_risunka}"
    }


@app.get("/images/{filename}")
@posledovatelno
def get_image(filename: str, token: str = Header(...), vremya: str = Header(...)):
    polzovatel = podpis_servis.verifik(token, vremya, [filename])
    if not polzovatel:
        raise HTTPException(status_code=401, detail="подпись не действительна")
    if not any(zapis["user_id"] == polzovatel["id"] and zapis["image_filename"] == filename for zapis in istoriya_hran.zagryzka()):
        raise HTTPException(status_code=404, detail="файл не найден")
    # Защита от path traversal
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="некорректное имя файла")

    path = os.path.join(papka_izobrazheniy, filename)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="файл не найден")
    with open(path, "rb") as fail:
        return Response(fail.read(), media_type="image/png")


@app.get("/history")
@posledovatelno
def poluchit_istoriyu(token: str = Header(...), vremya: str = Header(...)):
    polzovatel = podpis_servis.verifik(token, vremya, [])
    if not polzovatel:
        raise HTTPException(status_code=401, detail="подпись не действительна")

    istoriya = istoriya_hran.zagryzka()
    istoriya_polzovatelya = [zapis for zapis in istoriya if zapis["user_id"] == polzovatel["id"]]
    return {"status": 200, "history": istoriya_polzovatelya, "total": len(istoriya_polzovatelya)}


@app.get("/history/{id_zapisi}")
@posledovatelno
def poluchit_zapis(id_zapisi: int, token: str = Header(...), vremya: str = Header(...)):
    parametry = [id_zapisi]
    polzovatel = podpis_servis.verifik(token, vremya, parametry)
    if not polzovatel:
        raise HTTPException(status_code=401, detail="подпись не действительна")

    istoriya = istoriya_hran.zagryzka()
    for zapis in istoriya:
        if zapis["id"] == id_zapisi and zapis["user_id"] == polzovatel["id"]:
            return {"status": 200, "zapis": zapis}

    raise HTTPException(status_code=404, detail="нет такой записи")


@app.patch("/history/{id_zapisi}")
@posledovatelno
def obnovit_zapis(id_zapisi: int, dannye: ObnovlenieIstorii, token: str = Header(...), vremya: str = Header(...)):
    parametry = [id_zapisi, dannye.n]
    polzovatel = podpis_servis.verifik(token, vremya, parametry)
    if not polzovatel:
        raise HTTPException(status_code=401, detail="подпись не действительна")

    if dannye.n is None:
        raise HTTPException(status_code=400, detail="нечего обновлять")

    istoriya = istoriya_hran.zagryzka()
    for zapis in istoriya:
        if zapis["id"] == id_zapisi and zapis["user_id"] == polzovatel["id"]:
            staroe_imya = zapis["image_filename"]
            zapis["n"] = dannye.n
            zapis["primes"] = ReshetoSundarama.prostye_do_n(dannye.n)
            zapis["image_filename"] = ReshetoSundarama.sozdat_risunok(polzovatel["id"], dannye.n, zapis["primes"])
            istoriya_hran.sohran(istoriya)
            staryi_put = os.path.join(papka_izobrazheniy, staroe_imya)
            if os.path.isfile(staryi_put):
                os.remove(staryi_put)
            return {"status": 200, "message": "запись обновлена", "zapis": zapis}

    raise HTTPException(status_code=404, detail="нет такой записи")


@app.delete("/history/{id_zapisi}")
@posledovatelno
def udalit_zapis(id_zapisi: int, token: str = Header(...), vremya: str = Header(...)):
    parametry = [id_zapisi]
    polzovatel = podpis_servis.verifik(token, vremya, parametry)
    if not polzovatel:
        raise HTTPException(status_code=401, detail="подпись не действительна")

    istoriya = istoriya_hran.zagryzka()
    novaya_istoriya = []
    udaleno = False

    for zapis in istoriya:
        if zapis["id"] == id_zapisi and zapis["user_id"] == polzovatel["id"]:
            udaleno = True
            put_risunka = os.path.join(papka_izobrazheniy, zapis.get("image_filename", ""))
            if os.path.exists(put_risunka):
                try:
                    os.remove(put_risunka)
                except OSError:
                    pass
            continue
        novaya_istoriya.append(zapis)

    if not udaleno:
        raise HTTPException(status_code=404, detail="нет такой записи")

    istoriya_hran.sohran(novaya_istoriya)
    return {"status": 200, "message": "запись удалена"}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)