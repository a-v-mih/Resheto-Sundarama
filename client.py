import hashlib
import time
from pathlib import Path
from io import BytesIO
from getpass import getpass
import requests
from PIL import Image

ADRES_SERVERA = 'http://127.0.0.1:8000'
PAPKA_RISUNKOV = Path(__file__).resolve().parent / 'risunki'

class Klient:
    def __init__(self):
        self.kluch = None

    def zagolovki(self, parametry):
        vremya = str(int(time.time() * 1000))
        stroka = ''.join('' if p is None else str(p) for p in parametry)
        podpis = hashlib.md5((stroka + vremya + self.kluch).encode()).hexdigest()
        return {'token': podpis, 'vremya': vremya}

    def zapros(self, metod, put, dannye=None, parametry=(), bez_podpisi=False):
        try:
            otvet = requests.request(metod, ADRES_SERVERA + put, json=dannye,
                headers={} if bez_podpisi else self.zagolovki(parametry), timeout=10)
            if not otvet.ok:
                print('Ошибка', otvet.status_code, ':', otvet.json().get('detail', otvet.text))
                return None
            return otvet
        except (requests.RequestException, ValueError) as oshibka:
            print('Ошибка запроса:', oshibka)
            return None

    def vhod(self, registraciya=False):
        imya = input('Имя пользователя: ')
        parol = getpass('Пароль: ')
        otvet = self.zapros('POST', '/register' if registraciya else '/auto',
            {'username': imya, 'password': parol}, bez_podpisi=True)
        if otvet is not None:
            self.kluch = otvet.json()['api_key']
            print(otvet.json()['message'])

    def profil(self):
        otvet = self.zapros('GET', '/me')
        if otvet is not None:
            print('ID:', otvet.json()['id'], '\nИмя:', otvet.json()['username'])

    def smena_parolya(self):
        staryj = getpass('Старый пароль: ')
        novyj = getpass('Новый пароль: ')
        otvet = self.zapros('PATCH', '/password', {'old_password': staryj,
            'new_password': novyj}, [staryj, novyj])
        if otvet is not None:
            print(otvet.json()['message'])

    def risunok(self, imya):
        otvet = self.zapros('GET', '/images/' + imya, parametry=[imya])
        if otvet is None:
            return
        try:
            if input('Открыть изображение? (да/нет): ').lower() == 'да':
                with Image.open(BytesIO(otvet.content)) as kartinka:
                    kartinka.show()
            if input('Сохранить PNG? (да/нет): ').lower() == 'да':
                PAPKA_RISUNKOV.mkdir(exist_ok=True)
                put = PAPKA_RISUNKOV / Path(imya).name
                put.write_bytes(otvet.content)
                print('Изображение сохранено:', put)
        except OSError as oshibka:
            print('Ошибка изображения:', oshibka)

    def generaciya(self):
        n = vvod_chisla('Введите N (от 1 до 50): ', granica=True)
        if n is None:
            return
        print('Генерация решета...')
        otvet = self.zapros('POST', '/generate', {'n': n}, [n])
        if otvet is not None:
            dannye = otvet.json()
            print('Генерация завершена. Простые числа:', dannye['primes'])
            print('Количество:', len(dannye['primes']))
            self.risunok(dannye['image_url'].rsplit('/', 1)[-1])

    def istoriya(self):
        otvet = self.zapros('GET', '/history')
        if otvet is not None:
            dannye = otvet.json()
            print('Количество записей:', dannye['total'])
            for zapis in dannye['history']:
                pechat_zapisi(zapis)

    def odna_zapis(self):
        nomer = vvod_chisla('ID записи: ')
        if nomer is None:
            return
        otvet = self.zapros('GET', f'/history/{nomer}', parametry=[nomer])
        if otvet is not None:
            zapis = otvet.json()['zapis']
            pechat_zapisi(zapis)
            self.risunok(zapis['image_filename'])

    def izmenit_zapis(self):
        nomer = vvod_chisla('ID записи: ')
        if nomer is None:
            return
        n = vvod_chisla('Новое N (от 1 до 50): ', granica=True)
        if n is None:
            return
        otvet = self.zapros('PATCH', f'/history/{nomer}', {'n': n}, [nomer, n])
        if otvet is not None:
            print(otvet.json()['message'])
            pechat_zapisi(otvet.json()['zapis'])

    def udalit_zapis(self):
        nomer = vvod_chisla('ID записи: ')
        if nomer is not None:
            otvet = self.zapros('DELETE', f'/history/{nomer}', parametry=[nomer])
            if otvet is not None:
                print(otvet.json()['message'])


def vvod_chisla(soobshenie, granica=False):
    try:
        chislo = int(input(soobshenie))
        if granica and not 1 <= chislo <= 50:
            print('N должно быть от 1 до 50')
            return None
        return chislo
    except ValueError:
        print('Необходимо ввести целое число')
        return None


def pechat_zapisi(zapis):
    print('ID:', zapis['id'], '| N:', zapis['n'])
    print('Простые числа:', zapis['primes'])
    print('Изображение:', zapis['image_filename'])
    print('Время:', zapis['vremya'])


def zapusk():
    klient = Klient()
    while True:
        if klient.kluch is None:
            print('\n=== РЕШЕТО СУНДАРАМА ===\n1. Регистрация\n2. Авторизация\n0. Выход из приложения')
            vybor = input('Выберите действие: ')
            if vybor == '0':
                break
            if vybor in ('1', '2'):
                klient.vhod(vybor == '1')
            else:
                print('Неизвестная команда')
        else:
            print('\n=== ОСНОВНОЕ МЕНЮ ===\n1. Информация о пользователе\n2. Изменить пароль\n3. Генерация решета Сундарама\n4. Просмотр истории\n5. Просмотр записи истории\n6. Изменение записи истории\n7. Удаление записи истории\n0. Выйти из аккаунта')
            vybor = input('Выберите действие: ')
            deystviya = {'1': klient.profil, '2': klient.smena_parolya,
                '3': klient.generaciya, '4': klient.istoriya, '5': klient.odna_zapis,
                '6': klient.izmenit_zapis, '7': klient.udalit_zapis}
            if vybor == '0':
                klient.kluch = None
            elif vybor in deystviya:
                deystviya[vybor]()
            else:
                print('Неизвестная команда')

if __name__ == '__main__':
    try:
        zapusk()
    except (KeyboardInterrupt, EOFError):
        print('\nРабота завершена')
