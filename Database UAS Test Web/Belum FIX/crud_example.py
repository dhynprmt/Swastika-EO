import os
from sqlalchemy import create_engine, Column, String, text
from sqlalchemy.orm import sessionmaker, declarative_base

# 0. KONFIGURASI DATABASE

DATABASE_URI = "mysql+pymysql://root:wahyu%40yu11223@127.0.0.1/event_organizer_fix?charset=utf8mb4"

try:
    engine = create_engine(DATABASE_URI, echo=False)
except Exception as e:
    print(f"ERROR: Gagal membuat engine koneksi: {e}")
    print("Pastikan MySQL berjalan dan format URI benar.")
    exit()

Base = declarative_base()
Session = sessionmaker(bind=engine)

# 1. DEFINISI MODEL (5 TABEL UTAMA)

# Tabel 1: Klien
class Klien(Base):
    __tablename__ = 'klien'
    klien_id = Column(String(4), primary_key=True)
    nama_klien = Column(String(100), nullable=False)
    def __repr__(self):
        return f"<Klien(id='{self.klien_id}', nama='{self.nama_klien}')>"

# Tabel 2: Package
class Package(Base):
    __tablename__ = 'package'
    package_id = Column(String(4), primary_key=True)
    jenis_package = Column(String(50), nullable=False)
    def __repr__(self):
        return f"<Package(id='{self.package_id}', jenis='{self.jenis_package}')>"

# Tabel 3: Event
class Event(Base):
    __tablename__ = 'event'
    event_id = Column(String(4), primary_key=True)
    jenis_event = Column(String(50), nullable=False)
    def __repr__(self):
        return f"<Event(id='{self.event_id}', jenis='{self.jenis_event}')>"

# Tabel 4: Staf
class Staf(Base):
    __tablename__ = 'staf'
    staf_id = Column(String(4), primary_key=True)
    staf_nama = Column(String(100), nullable=False)
    def __repr__(self):
        return f"<Staf(id='{self.staf_id}', nama='{self.staf_nama}')>"

# Tabel 5: Vendor (memiliki Foreign Key ke Staf)
class Vendor(Base):
    __tablename__ = 'vendor'
    vendor_id = Column(String(4), primary_key=True)
    vendor_nama = Column(String(100), nullable=False)
    vendor_kategori = Column(String(50), nullable=False)
    vendor_harga = Column(String(15), nullable=True) 
    staf_id = Column(String(4), nullable=False) 
    def __repr__(self):
        return f"<Vendor(id='{self.vendor_id}', nama='{self.vendor_nama}', PIC='{self.staf_id}')>"

# Membuat semua tabel
try:
    Base.metadata.create_all(engine)
    print("Semua tabel dasar (Klien, Package, Event, Staf, Vendor) berhasil dibuat atau sudah ada.")
except Exception as e:
    print(f"ERROR: Gagal membuat tabel. {e}")
    exit()

# 2. FUNGSI CRUD DAN SEEDING (DAL)

# FUNGSI BANTU CLEANUP RELASI (Penghapusan Berjenjang Manual)
def cleanup_klien_relations(session, klien_id):
    """Menghapus data Booking, Booking_Staf, dan Booking_Vendor terkait klien."""
    
    booking_ids_to_delete = session.execute(
        text("SELECT booking_id FROM booking WHERE klien_id = :k_id"),
        {"k_id": klien_id}
    ).fetchall()
    
    if not booking_ids_to_delete:
        return 

    print(f"  > Menghapus {len(booking_ids_to_delete)} booking terkait (aksi cascading manual)...")
    
    for (b_id,) in booking_ids_to_delete:
        # Hapus dari tabel perantara M:M (child dari Booking)
        session.execute(text("DELETE FROM booking_vendor WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking_staf WHERE booking_id = :b_id"), {"b_id": b_id})
        
        # Hapus dari tabel Booking utama
        session.execute(text("DELETE FROM booking WHERE booking_id = :b_id"), {"b_id": b_id})
        
    session.commit()
    print("  > Pembersihan Booking Selesai.")

# Fungsi Dasar CRUD (Diperbarui)
def _create_entity(session, entity):
    try:
        session.add(entity)
        session.commit()
        print(f"Data baru dibuat: {entity}")
    except Exception as e:
        session.rollback()
        print(f"Gagal membuat data. Pastikan Foreign Key valid. Error: {e}")

def _delete_entity(session, entity, entity_id):
    if entity:
        # Pengecekan khusus untuk Klien
        if isinstance(entity, Klien):
            # Lakukan penghapusan data relasi terlebih dahulu
            print(f"  > Memulai pembersihan relasi untuk Klien ID: {entity_id}")
            cleanup_klien_relations(session, entity_id)

        try:
            session.delete(entity)
            session.commit()
            print(f"Data {entity.__class__.__name__} ID {entity_id} berhasil dihapus.")
        except Exception as e:
            session.rollback()
            print(f"GAGAL HAPUS: Pelanggaran Foreign Key. Hapus data relasi terlebih dahulu. Error: {e}")
    else:
        print(f"Data ID {entity_id} tidak ditemukan.")

def get_all_entities(session, EntityClass):
    data_list = session.query(EntityClass).all()
    print(f"\n--- Daftar Semua {EntityClass.__name__} ---")
    if not data_list:
        print("Tidak ada data ditemukan.")
    for data in data_list:
        print(data)

# FUNGSI SEEDING LENGKAP (TIDAK BERUBAH) 
def seed_all_data(session):
    # ... (Semua logika seeding Klien, Package, Event, Staf, Vendor di sini) ...
    print("\nMenambahkan data awal...")

    # Seed Klien
    klien_data = [("K001", "Andi Wijaya"), ("K002", "Sari Lestari"), ("K003", "Putu Adi"),
                  ("K004", "Wayan Sutra"), ("K005", "Ni Komang Ayu"), ("K006", "Made Antara"),
                  ("K007", "Kadek Aria"), ("K099", "Klien Uji Coba")]
    for id, nama in klien_data:
        if not session.query(Klien).filter_by(klien_id=id).first():
            _create_entity(session, Klien(klien_id=id, nama_klien=nama))

    # Seed Package
    package_data = [("P001", "Diamond"), ("P002", "Gold"), ("P003", "Silver"), ("P004", "Bronze")]
    for id, jenis in package_data:
        if not session.query(Package).filter_by(package_id=id).first():
            _create_entity(session, Package(package_id=id, jenis_package=jenis))

    # Seed Event
    event_data = [("E001", "Pernikahan"), ("E002", "Seminar"), ("E003", "Konser"),
                  ("E004", "Ulang Tahun"), ("E005", "Gathering")]
    for id, jenis in event_data:
        if not session.query(Event).filter_by(event_id=id).first():
            _create_entity(session, Event(event_id=id, jenis_event=jenis))

    # Seed Staf
    staf_data = [("S001", "Budi"), ("S002", "Sinta"), ("S003", "Rina"), ("S004", "Dewa"),
                 ("S005", "Kirana"), ("S006", "Made"), ("S007", "Ratih"), ("S008", "Arya"),
                 ("S009", "Danvi"), ("S010", "Rubby")]
    for id, nama in staf_data:
        if not session.query(Staf).filter_by(staf_id=id).first():
            _create_entity(session, Staf(staf_id=id, staf_nama=nama))

    # Seed Vendor (Memerlukan Staf yang sudah ada)
    vendor_data = [
        ("V011", "Catering A", "Catering", "15000000", "S001"),
        ("V021", "Dekorasi A", "Dekorasi", "10000000", "S002"),
        ("V031", "Sound A", "Sound System", "5000000", "S003"),
        ("V041", "Dokumentasi A", "Dokumentasi", "3000000", "S005"),
        ("V051", "Lighting A", "Lighting", "10000000", "S004"),
    ]
    for id, nama, kategori, harga, pic_id in vendor_data:
        if not session.query(Vendor).filter_by(vendor_id=id).first():
            _create_entity(session, Vendor(vendor_id=id, vendor_nama=nama,
                                            vendor_kategori=kategori, vendor_harga=harga,
                                            staf_id=pic_id))
    print("\nSeeding Data Awal ke 5 Tabel Selesai!")


# 3. FUNGSI PENANGAN INTERAKTIF (TIDAK BERUBAH)

def execute_crud_operation(session, EntityClass, identifier_name):
    print(f"\nOperasi CRUD pada {EntityClass.__name__}")
    print("A. Create | B. Read All | C. Update | D. Delete | R. Back")
    choice = input("Pilih operasi: ").upper()
    
    if choice == 'R':
        return
    
    # READ ALL
    if choice == 'B':
        get_all_entities(session, EntityClass)
        return

    # CREATE
    if choice == 'A':
        entity_id = input(f"Masukkan ID {EntityClass.__name__} (mis: K101): ")
        if EntityClass == Klien:
            nama = input("Masukkan Nama Klien: ")
            _create_entity(session, Klien(klien_id=entity_id, nama_klien=nama))
        elif EntityClass == Event:
            jenis = input("Masukkan Jenis Event: ")
            _create_entity(session, Event(event_id=entity_id, jenis_event=jenis))
        elif EntityClass == Staf:
            nama = input("Masukkan Nama Staf: ")
            _create_entity(session, Staf(staf_id=entity_id, staf_nama=nama))
        elif EntityClass == Package:
            jenis = input("Masukkan Jenis Package: ")
            _create_entity(session, Package(package_id=entity_id, jenis_package=jenis))
        elif EntityClass == Vendor:
            nama = input("Nama Vendor: ")
            kategori = input("Kategori (Catering/Dekorasi): ")
            harga = input("Harga: ")
            staf_id = input("PIC Staf ID (Wajib, mis: S001): ")
            _create_entity(session, Vendor(vendor_id=entity_id, vendor_nama=nama, vendor_kategori=kategori, vendor_harga=harga, staf_id=staf_id))
        return

    # UPDATE / DELETE (memerlukan ID)
    entity_id = input(f"Masukkan ID {EntityClass.__name__} untuk dioperasikan: ")
    entity = session.query(EntityClass).filter_by(**{identifier_name: entity_id}).first()

    if not entity:
        print(f"Data ID {entity_id} tidak ditemukan.")
        return

    if choice == 'C':
        if EntityClass == Klien:
            new_name = input("Masukkan Nama Klien baru: ")
            entity.nama_klien = new_name
            session.commit()
            print(f"✨ Klien ID {entity_id} berhasil diupdate.")
        elif EntityClass == Package:
            new_jenis = input("Masukkan Jenis Package baru: ")
            entity.jenis_package = new_jenis
            session.commit()
            print(f"✨ Package ID {entity_id} berhasil diupdate.")
        # Tambahkan logika UPDATE untuk Event, Staf, dan Vendor
    
    elif choice == 'D':
        _delete_entity(session, entity, entity_id)

def start_application():
    session = Session()

    while True:
        print("\nAPLIKASI DAL SWASTIKA EVENT ORGANIZER")
        print("1. Kelola Klien")
        print("2. Kelola Package")
        print("3. Kelola Event")
        print("4. Kelola Staf")
        print("5. Kelola Vendor")
        print("9. Seed Data Awal")
        print("0. Keluar")
        
        main_choice = input("Pilih menu (1-5/9/0): ")

        if main_choice == '1':
            execute_crud_operation(session, Klien, 'klien_id')
        elif main_choice == '2':
            execute_crud_operation(session, Package, 'package_id')
        elif main_choice == '3':
            execute_crud_operation(session, Event, 'event_id')
        elif main_choice == '4':
            execute_crud_operation(session, Staf, 'staf_id')
        elif main_choice == '5':
            execute_crud_operation(session, Vendor, 'vendor_id')
        elif main_choice == '9':
            seed_all_data(session)
        elif main_choice == '0':
            print("Keluar dari aplikasi. Sampai jumpa!")
            break
        else:
            print("Pilihan tidak valid. Silakan coba lagi.")

    session.close()

# BLOK UTAMA

if __name__ == "__main__":
    print("Aplikasi DAL siap dijalankan.")
    start_application()