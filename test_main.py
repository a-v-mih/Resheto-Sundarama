import hashlib
import time
from io import BytesIO
import pytest
from PIL import Image
from fastapi.testclient import TestClient
import main as server

@pytest.fixture
def klient(tmp_path, monkeypatch):
    monkeypatch.setattr(server.user_hran, 'filename', str(tmp_path / 'user.json'))
    monkeypatch.setattr(server.istoriya_hran, 'filename', str(tmp_path / 'histor.json'))
    monkeypatch.setattr(server, 'papka_izobrazheniy', str(tmp_path / 'images'))
    with TestClient(server.app) as api:
        yield api


def registraciya(klient, imya='tester1', parol='Pass123'):
    return klient.post('/register', json={'username': imya, 'password': parol})


def vhod(klient, imya='tester1', parol='Pass123'):
    return klient.post('/auto', json={'username': imya, 'password': parol})


@pytest.fixture
def kluch(klient):
    return registraciya(klient).json()['api_key']


def zagolovki(kluch, parametry=(), sdvig=0, metka=None):
    vremya = metka if metka is not None else str(int(time.time()*1000)+sdvig)
    stroka = ''.join('' if p is None else str(p) for p in parametry)+vremya+kluch
    return {'token': hashlib.md5(stroka.encode()).hexdigest(), 'vremya': vremya}


def zapros(klient, kluch, metod, put, parametry=(), telo=None):
    return klient.request(metod, put, json=telo, headers=zagolovki(kluch,parametry))


def generaciya(klient, kluch, n=20):
    return zapros(klient,kluch,'POST','/generate',[n],{'n':n})


def test_registraciya(klient, kluch):
    assert len(kluch)==32
    zapis=server.user_hran.zagryzka()[0]
    assert zapis['password_hash']==hashlib.sha256(b'Pass123').hexdigest()
    assert 'password' not in zapis


def test_povtor(klient, kluch):
    assert registraciya(klient).status_code==400
    assert len(server.user_hran.zagryzka())==1


@pytest.mark.parametrize('imya,parol,kod',[('', 'Pass123',422),('   ','Pass123',400),('tester1','12345',422)])
def test_nevernaya_registraciya(klient,imya,parol,kod):
    assert registraciya(klient,imya,parol).status_code==kod


def test_vhod(klient,kluch):
    novyj=vhod(klient).json()['api_key']
    assert novyj!=kluch
    assert zapros(klient,kluch,'GET','/me').status_code==401
    assert zapros(klient,novyj,'GET','/me').json()['username']=='tester1'


@pytest.mark.parametrize('imya,parol,kod',[('tester1','wrong',401),('nouser','Pass123',404)])
def test_nevernyj_vhod(klient,kluch,imya,parol,kod):
    assert vhod(klient,imya,parol).status_code==kod


@pytest.mark.parametrize('staryj,novyj,kod',[('Pass123','NewPass123',200),('wrong','NewPass123',401),('Pass123','12345',400)])
def test_parol(klient,kluch,staryj,novyj,kod):
    assert zapros(klient,kluch,'PATCH','/password',[staryj,novyj],{'old_password':staryj,'new_password':novyj}).status_code==kod
    if kod==200:
        assert vhod(klient,parol=staryj).status_code==401
        assert vhod(klient,parol=novyj).status_code==200


@pytest.mark.parametrize('n,ozhidaemoe',[(1,[]),(2,[2]),(10,[2,3,5,7]),(20,[2,3,5,7,11,13,17,19]),(50,[2,3,5,7,11,13,17,19,23,29,31,37,41,43,47])])
def test_generaciya(klient,kluch,n,ozhidaemoe):
    otvet=generaciya(klient,kluch,n)
    assert otvet.status_code==200
    assert otvet.json()['primes']==ozhidaemoe
    put=otvet.json()['image_url']
    png=zapros(klient,kluch,'GET',put,[put.rsplit('/',1)[-1]])
    assert png.status_code==200
    with Image.open(BytesIO(png.content)) as risunok:
        assert risunok.format=='PNG'
        risunok.verify()
    assert zapros(klient,kluch,'GET','/history').json()['total']==1


def test_vse_granicy():
    for n in range(1,51):
        prostye=[k for k in range(2,n+1) if all(k%d for d in range(2,k))]
        assert server.ReshetoSundarama.prostye_do_n(n)==prostye


@pytest.mark.parametrize('n',[0,-1,51,'abc',1.5,True,'10'])
def test_nevernoe_n(klient,kluch,n):
    assert generaciya(klient,kluch,n).status_code==422
    assert zapros(klient,kluch,'GET','/history').json()['total']==0


def test_istoriya(klient,kluch):
    assert zapros(klient,kluch,'GET','/history').json()['total']==0
    generaciya(klient,kluch)
    zapis=zapros(klient,kluch,'GET','/history').json()['history'][0]
    nomer=zapis['id']; put=f'/history/{nomer}'
    assert zapros(klient,kluch,'GET',put,[nomer]).json()['zapis']==zapis
    otvet=zapros(klient,kluch,'PATCH',put,[nomer,10],{'n':10})
    assert otvet.status_code==200
    novaya=otvet.json()['zapis']
    assert novaya['primes']==[2,3,5,7] and novaya['n']==10
    assert novaya['image_filename']!=zapis['image_filename']
    assert zapros(klient,kluch,'GET','/images/'+zapis['image_filename'],[zapis['image_filename']]).status_code==404
    assert zapros(klient,kluch,'DELETE',put,[nomer]).status_code==200
    assert zapros(klient,kluch,'GET',put,[nomer]).status_code==404
    assert zapros(klient,kluch,'GET','/history').json()['total']==0


def test_izolyaciya(klient,kluch):
    generaciya(klient,kluch)
    zapis=zapros(klient,kluch,'GET','/history').json()['history'][0]
    drugoj=registraciya(klient,'tester2').json()['api_key']
    nomer=zapis['id']; put=f'/history/{nomer}'
    assert zapros(klient,drugoj,'GET','/history').json()['total']==0
    for metod in ['GET','PATCH','DELETE']:
        assert zapros(klient,drugoj,metod,put,[nomer,10] if metod=='PATCH' else [nomer],{'n':10} if metod=='PATCH' else None).status_code==404
    imya=zapis['image_filename']
    assert zapros(klient,drugoj,'GET','/images/'+imya,[imya]).status_code==404


def test_podpis(klient,kluch):
    assert klient.get('/me').status_code==422
    assert klient.get('/me',headers=zagolovki('wrong')).status_code==401
    assert zapros(klient,kluch,'POST','/generate',[10],{'n':20}).status_code==401


@pytest.mark.parametrize('sdvig,kod',[(-240000,200),(-360000,401),(360000,401)])
def test_vremya(klient,kluch,sdvig,kod):
    assert klient.get('/me',headers=zagolovki(kluch,sdvig=sdvig)).status_code==kod


def test_nevernaya_metka(klient,kluch):
    assert klient.get('/me',headers=zagolovki(kluch,metka='abc')).status_code==401


def test_raznye_risunki(klient,kluch):
    assert generaciya(klient,kluch).json()['image_url']!=generaciya(klient,kluch).json()['image_url']


def test_vremya_generacii(klient,kluch):
    nachalo=time.perf_counter()
    assert generaciya(klient,kluch,50).status_code==200
    assert time.perf_counter()-nachalo<2
