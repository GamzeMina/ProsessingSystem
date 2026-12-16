def rwx_sembol(rakam):
    tablo = {
        0: "---",
        1: "--x",
        2: "-w-",
        3: "-wx",
        4: "r--",
        5: "r-x",
        6: "rw-",
        7: "rwx",
    }
    return tablo.get(rakam, "---")


def izin_aciklama(rakam, tur):
    r = bool(rakam & 4)
    w = bool(rakam & 2)
    x = bool(rakam & 1)
    parcalar = []
    if tur == "dizin":
        if r:
            parcalar.append("listeleme(r)")
        if w:
            parcalar.append("ekle/sil(w)")
        if x:
            parcalar.append("dizine girme/cd(x)")
    else:
        if r:
            parcalar.append("okuma(r)")
        if w:
            parcalar.append("yazma(w)")
        if x:
            parcalar.append("çalıştırma(x)")
    return ", ".join(parcalar) if parcalar else "yetki yok"


def sembolik_chmod_uygula(eski_kod, ifade):
    kod_str = str(eski_kod).zfill(3)
    u, g, o = int(kod_str[0]), int(kod_str[1]), int(kod_str[2])

    if "+" in ifade:
        op = "+"
        kimler, yetkiler = ifade.split("+", 1)
    elif "-" in ifade:
        op = "-"
        kimler, yetkiler = ifade.split("-", 1)
    else:
        raise ValueError("Geçersiz sembolik ifade")

    maske = 0
    for ch in yetkiler:
        if ch == "r":
            maske |= 4
        elif ch == "w":
            maske |= 2
        elif ch == "x":
            maske |= 1

    hedefler = set(kimler)
    if "a" in hedefler or not hedefler:
        hedefler = {"u", "g", "o"}

    def guncelle(val):
        return (val | maske) if op == "+" else (val & ~maske)

    if "u" in hedefler:
        u = guncelle(u)
    if "g" in hedefler:
        g = guncelle(g)
    if "o" in hedefler:
        o = guncelle(o)

    return int(f"{u}{g}{o}")


def umask_hesapla(taban_oktal, umask_str):
    u_mask = int(umask_str.zfill(4)[-3:])
    b_str = str(taban_oktal).zfill(3)
    m_str = str(u_mask).zfill(3)
    sonuc = ""
    for i in range(3):
        b_val = int(b_str[i])
        m_val = int(m_str[i])
        sonuc += str(b_val & ~m_val)
    return int(sonuc)


def islem_normalize(metin):
    m = metin.strip().lower().replace("ı", "i").replace("ş", "s").replace("ç", "c")
    if m in ("oku", "okuma", "r"):
        return "oku", 4
    if m in ("yaz", "yazma", "w"):
        return "yaz", 2
    if m in ("calistir", "calistirma", "x"):
        return "calistir", 1
    return None, None


def vfs_erisim_testi(nesne, fs_tipi, kisi, islem_girdisi):
    islem, gereken = islem_normalize(islem_girdisi)
    if gereken is None:
        print("\n[Bilgi] Geçersiz işlem. 'oku', 'yaz' veya 'calistir' yazın.")
        return

    kod_str = str(nesne["izin"]).zfill(3)
    u_puan, g_puan, o_puan = int(kod_str[0]), int(kod_str[1]), int(kod_str[2])

    kisi_temiz = kisi.strip().lower()
    if kisi_temiz == nesne["sahip"].lower():
        aktif_puan = u_puan
        rol = f"SAHİP ({nesne['sahip']})"
    elif kisi_temiz == "hamza":
        aktif_puan = g_puan
        rol = f"GRUP ÜYESİ ({nesne['grup']})"
    else:
        aktif_puan = o_puan
        rol = "DİĞERLERİ"

    print("\n================ VFS ERİŞİM AKIŞI ================")
    print(f"1. Sistem Çağrısı : '{kisi.strip()}' -> '{nesne['ad']}' ({nesne['tur']}) üzerinde '{islem}' isteği gönderdi.")
    print(f"2. VFS Katmanı     : Çağrı alındı; '{fs_tipi}' dosya sistemi için Superblock aktif.")
    print(f"3. Dentry -> Inode : '{nesne['ad']}' girdisi Inode #{nesne['inode']} ile eşleştirildi.")

    if fs_tipi.lower() in ("fat32", "exfat"):
        print(f"4. İzin Denetimi   : {fs_tipi} dosya sisteminde POSIX rwx/sahip izin desteği YOKTUR.")
        print(f"5. SONUÇ           : İZİN VERİLDİ (Dosya sistemi izin kısıtlaması uygulamıyor).")
        print("==================================================")
        return

    print(f"4. İzin Denetimi   : {rol} | İzin Kodu: {kod_str} ({rwx_sembol(aktif_puan)}) | Yetkiler: {izin_aciklama(aktif_puan, nesne['tur'])}")

    if (aktif_puan & gereken) == gereken:
        print(f"5. SONUÇ           : İZİN VERİLDİ -> VFS isteği {fs_tipi} blok katmanına iletti.")
    else:
        print("5. SONUÇ           : ERİŞİM REDDEDİLDİ -> Permission denied (Yetki yetersiz).")
    print("==================================================")


def nesne_listele(nesneler, aktif_id):
    print("\n--- SİMÜLASYON NESNELERİ ---")
    for idx, n in enumerate(nesneler, start=1):
        secili = " <-- AKTİF" if n["id"] == aktif_id else ""
        k = str(n["izin"]).zfill(3)
        sembol = f"{'d' if n['tur'] == 'dizin' else '-'}{rwx_sembol(int(k[0]))}{rwx_sembol(int(k[1]))}{rwx_sembol(int(k[2]))}"
        print(f"{idx}. [{n['tur'].upper():5}] {n['ad']:16} | {sembol} ({k}) | Inode #{n['inode']} | Sahip: {n['sahip']:6} | Grup: {n['grup']}{secili}")


def main():
    fs_tipi = "ext4"
    umask_deger = "0022"
    sonraki_inode = 5000

    nesneler = [
        {"id": 1, "ad": "ortak", "tur": "dizin", "inode": 4810, "sahip": "Murat", "grup": "proje_ekibi", "izin": 755},
        {"id": 2, "ad": "ortak/rapor.txt", "tur": "dosya", "inode": 4811, "sahip": "Murat", "grup": "proje_ekibi", "izin": 664},
        {"id": 3, "ad": "gizli.txt", "tur": "dosya", "inode": 4812, "sahip": "Murat", "grup": "proje_ekibi", "izin": 600},
        {"id": 4, "ad": "derle.sh", "tur": "dosya", "inode": 4813, "sahip": "Murat", "grup": "proje_ekibi", "izin": 644},
    ]
    aktif_id = 2

    while True:
        aktif = next(x for x in nesneler if x["id"] == aktif_id)
        k = str(aktif["izin"]).zfill(3)

        print("\n==================================================")
        print(f"Dosya Sistemi: {fs_tipi} | Umask: {umask_deger}")
        print(f"Aktif Nesne  : {aktif['ad']} ({aktif['tur']}) | Inode #{aktif['inode']}")
        print(f"Sahip / Grup : {aktif['sahip']} : {aktif['grup']} | İzin: {k}")
        print(f"  Sahip ({aktif['sahip']}) : {k[0]} -> {rwx_sembol(int(k[0]))} ({izin_aciklama(int(k[0]), aktif['tur'])})")
        print(f"  Grup (Hamza) : {k[1]} -> {rwx_sembol(int(k[1]))} ({izin_aciklama(int(k[1]), aktif['tur'])})")
        print(f"  Diğerleri    : {k[2]} -> {rwx_sembol(int(k[2]))} ({izin_aciklama(int(k[2]), aktif['tur'])})")
        print("==================================================")
        print("1 - Nesneleri listele ve aktif nesneyi seç")
        print("2 - umask ayarla ve YENİ dosya/dizin oluştur (mevcut nesnelere dokunmaz)")
        print("3 - chmod uygula (sayısal örn. 755/664/600 veya sembolik örn. u+x/g+w)")
        print("4 - chown uygula (sahip ve/veya grup değiştir: örn. Hamza, Hamza:dev, :dev)")
        print("5 - Erişim ve VFS testi yap (Murat / Hamza / Dışarıdaki -> oku / yaz / calistir)")
        print("6 - Dosya sistemi türünü değiştir (ext4 / FAT32)")
        print("0 - Çıkış")

        secim = input("\nSeçimin: ").strip()

        if secim == "1":
            nesne_listele(nesneler, aktif_id)
            no = input("Aktif yapmak istediğin nesne numarası (boş bırakırsan değişmez): ").strip()
            if no.isdigit():
                idx = int(no) - 1
                if 0 <= idx < len(nesneler):
                    aktif_id = nesneler[idx]["id"]
                    print(f"Aktif nesne '{nesneler[idx]['ad']}' olarak seçildi.")

        elif secim == "2":
            yeni_u = input("Yeni umask (ör. 0022 veya 0077): ").strip() or umask_deger
            umask_deger = yeni_u
            tur_sec = input("Yeni nesne türü ('dosya' veya 'dizin'): ").strip().lower()
            tur = "dizin" if tur_sec == "dizin" else "dosya"
            varsayilan_ad = "yeni_dizin" if tur == "dizin" else "yeni_dosya.txt"
            ad = input(f"Yeni ad (varsayılan {varsayilan_ad}): ").strip() or varsayilan_ad
            taban = 777 if tur == "dizin" else 666
            hesaplanan = umask_hesapla(taban, umask_deger)

            yeni_id = max(x["id"] for x in nesneler) + 1
            sonraki_inode += 1
            yeni_nesne = {
                "id": yeni_id,
                "ad": ad,
                "tur": tur,
                "inode": sonraki_inode,
                "sahip": "Murat",
                "grup": "proje_ekibi",
                "izin": hesaplanan,
            }
            nesneler.append(yeni_nesne)
            aktif_id = yeni_id
            print(f"[umask] Taban {taban} - maske {umask_deger} => '{ad}' başlangıç izni {str(hesaplanan).zfill(3)} ile oluşturuldu. Eski nesneler değişmedi.")

        elif secim == "3":
            if fs_tipi.lower() in ("fat32", "exfat"):
                print(f"[uyarı] {fs_tipi} izin desteklemez; izin kodu görsel olarak kaydedilse de erişim denetiminde etki etmez.")
            ifade = input("İzin (sayısal örn. 755, 664, 600 veya sembolik örn. u+x, g+w): ").strip()
            try:
                if ifade.isdigit() and len(ifade) == 3:
                    aktif["izin"] = int(ifade)
                else:
                    aktif["izin"] = sembolik_chmod_uygula(aktif["izin"], ifade)
                print(f"[chmod] '{aktif['ad']}' izni {str(aktif['izin']).zfill(3)} oldu.")
            except Exception:
                print("Geçersiz izin formatı.")

        elif secim == "4":
            if fs_tipi.lower() in ("fat32", "exfat"):
                print(f"[uyarı] {fs_tipi} sahiplik/izin desteği sunmaz.")
            girdi = input("Yeni sahip/grup (örn. Hamza, Hamza:dev veya :dev): ").strip()
            if ":" in girdi:
                y_sahip, y_grup = girdi.split(":", 1)
                if y_sahip.strip():
                    aktif["sahip"] = y_sahip.strip()
                if y_grup.strip():
                    aktif["grup"] = y_grup.strip()
            else:
                if girdi:
                    aktif["sahip"] = girdi
            print(f"[chown] '{aktif['ad']}' -> Sahip: {aktif['sahip']} | Grup: {aktif['grup']}")

        elif secim == "5":
            kisi = input("Kişi (Murat / Hamza / Dışarıdaki): ").strip()
            islem = input("İşlem (oku / yaz / calistir): ").strip()
            vfs_erisim_testi(aktif, fs_tipi, kisi, islem)

        elif secim == "6":
            yeni_fs = input("Dosya sistemi (ext4 / FAT32): ").strip()
            if yeni_fs.lower() in ("ext4", "fat32", "exfat"):
                fs_tipi = "FAT32" if yeni_fs.lower() == "fat32" else ("exFAT" if yeni_fs.lower() == "exfat" else "ext4")
                print(f"[fs] Aktif dosya sistemi '{fs_tipi}' olarak ayarlandı.")
            else:
                print("Desteklenenler: ext4, FAT32")

        elif secim == "0":
            break


if __name__ == "__main__":
    main()