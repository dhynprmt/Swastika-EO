import os
from sqlalchemy import create_engine, Column, String, text # Import 'text' untuk Raw SQL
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

class Klien(Base):
    __tablename__ = 'klien'
    klien_id = Column(String(4), primary_key=True)
    nama_klien = Column(String(100), nullable=False)
    def __repr__(self): return f"<Klien(id='{self.klien_id}', nama='{self.nama_klien}')>"

class Package(Base):
    __tablename__ = 'package'
    package_id = Column(String(4), primary_key=True)
    jenis_package = Column(String(50), nullable=False)
    def __repr__(self): return f"<Package(id='{self.package_id}', jenis='{self.jenis_package}')>"

class Event(Base):
    __tablename__ = 'event'
    event_id = Column(String(4), primary_key=True)
    jenis_event = Column(String(50), nullable=False)
    def __repr__(self): return f"<Event(id='{self.event_id}', jenis='{self.jenis_event}')>"

class Staf(Base):
    __tablename__ = 'staf'
    staf_id = Column(String(4), primary_key=True)
    staf_nama = Column(String(100), nullable=False)
    def __repr__(self): return f"<Staf(id='{self.staf_id}', nama='{self.staf_nama}')>"

class Vendor(Base):
    __tablename__ = 'vendor'
    vendor_id = Column(String(4), primary_key=True)
    vendor_nama = Column(String(100), nullable=False)
    vendor_kategori = Column(String(50), nullable=False)
    vendor_harga = Column(String(15), nullable=True) 
    staf_id = Column(String(4), nullable=False) 
    def __repr__(self): return f"<Vendor(id='{self.vendor_id}', nama='{self.vendor_nama}', PIC='{self.staf_id}')>"

# Membuat semua tabel
try:
    Base.metadata.create_all(engine)
    print("Semua tabel dasar (Klien, Package, Event, Staf, Vendor) berhasil dibuat atau sudah ada.")
except Exception as e:
    print(f"ERROR: Gagal membuat tabel. {e}")
    exit()

# 2. FUNGSI CRUD, SEEDING, DAN CLEANUP

# FUNGSI BANTU CLEANUP RELASI
def cleanup_klien_relations(session, klien_id):
    booking_ids_to_delete = session.execute(
        text("SELECT booking_id FROM booking WHERE klien_id = :k_id"),
        {"k_id": klien_id}
    ).fetchall()
    
    if not booking_ids_to_delete:
        return 

    print(f"  > Menghapus {len(booking_ids_to_delete)} booking terkait (aksi cascading manual)...")
    
    for (b_id,) in booking_ids_to_delete:
        session.execute(text("DELETE FROM booking_vendor WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking_staf WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking WHERE booking_id = :b_id"), {"b_id": b_id})
        
    session.commit()
    print("  > Pembersihan Booking Selesai.")

# Fungsi Dasar CRUD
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
        if isinstance(entity, Klien):
            print(f"  > Memulai pembersihan relasi untuk Klien ID: {entity_id}")
            cleanup_klien_relations(session, entity_id)

        try:
            session.delete(entity)
            session.commit()
            print(f"Data {entity.__class__.__name__} ID {entity_id} berhasil dihapus.")
        except Exception as e:
            session.rollback()
            print(f"GAGAL HAPUS: Pelanggaran Foreign Key. Error: {e}")
    else:
        print(f"Data ID {entity_id} tidak ditemukan.")

def get_all_entities(session, EntityClass):
    data_list = session.query(EntityClass).all()
    print(f"\n--- Daftar Semua {EntityClass.__name__} ---")
    if not data_list:
        print("Tidak ada data ditemukan.")
    for data in data_list:
        print(data)

# FUNGSI SEEDING LENGKAP
def seed_all_data(session):
    print("\nMenambahkan data awal...")

    klien_data = [("K001", "Andi Wijaya"), ("K002", "Sari Lestari"), ("K003", "Putu Adi"),
                  ("K004", "Wayan Sutra"), ("K005", "Ni Komang Ayu"), ("K006", "Made Antara"),
                  ("K007", "Kadek Aria"), ("K099", "Klien Uji Coba")]
    for id, nama in klien_data:
        if not session.query(Klien).filter_by(klien_id=id).first():
            _create_entity(session, Klien(klien_id=id, nama_klien=nama))

    package_data = [("P001", "Diamond"), ("P002", "Gold"), ("P003", "Silver"), ("P004", "Bronze")]
    for id, jenis in package_data:
        if not session.query(Package).filter_by(package_id=id).first():
            _create_entity(session, Package(package_id=id, jenis_package=jenis))

    event_data = [("E001", "Pernikahan"), ("E002", "Seminar"), ("E003", "Konser"),
                  ("E004", "Ulang Tahun"), ("E005", "Gathering")]
    for id, jenis in event_data:
        if not session.query(Event).filter_by(event_id=id).first():
            _create_entity(session, Event(event_id=id, jenis_event=jenis))

    staf_data = [("S001", "Budi"), ("S002", "Sinta"), ("S003", "Rina"), ("S004", "Dewa"),
                 ("S005", "Kirana"), ("S006", "Made"), ("S007", "Ratih"), ("S008", "Arya"),
                 ("S009", "Danvi"), ("S010", "Rubby")]
    for id, nama in staf_data:
        if not session.query(Staf).filter_by(staf_id=id).first():
            _create_entity(session, Staf(staf_id=id, staf_nama=nama))

    vendor_data = [
        ("V011", "Catering A", "Catering", "15000000", "S001"), ("V021", "Dekorasi A", "Dekorasi", "10000000", "S002"), 
        ("V031", "Sound A", "Sound System", "5000000", "S003"), ("V041", "Dokumentasi A", "Dokumentasi", "3000000", "S005"),
        ("V051", "Lighting A", "Lighting", "10000000", "S004"),
    ]
    for id, nama, kategori, harga, pic_id in vendor_data:
        if not session.query(Vendor).filter_by(vendor_id=id).first():
            _create_entity(session, Vendor(vendor_id=id, vendor_nama=nama,
                                            vendor_kategori=kategori, vendor_harga=harga,
                                            staf_id=pic_id))
    print("\nSeeding Data Awal ke 5 Tabel Selesai!")

# 3. AKSES OBJEK DB LANJUT (PERSYARATAN 2)

def access_advanced_objects(session):
    print("\n")
    print("DEMO AKSES OBJEK DATABASE TINGKAT LANJUT")
    
    # 1. AKSES VIEW
    print("\n1. AKSES VIEW: v_booking_summary")
    try:
        # Memastikan tabel booking_audit ada
        session.execute(text("CREATE TABLE IF NOT EXISTS booking_audit (id INT AUTO_INCREMENT PRIMARY KEY, booking_id CHAR(4), action VARCHAR(50), detail TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"))
        # Membuat booking dummy untuk View
        session.execute(text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, total_biaya) VALUES ('B999', 'K001', 'E001', 'P001', '2025-12-31', 'UNPAID', 1000000)"))
        session.commit()
        
        res = session.execute(text("SELECT booking_id, nama_klien, status FROM v_booking_summary LIMIT 3"))
        print("Booking Summary (Top 3):")
        for row in res.fetchall():
            print(f"  - ID: {row.booking_id}, Klien: {row.nama_klien}, Status: {row.status}")
    except Exception as e:
        print(f"Gagal akses View. Pastikan View dan tabel Booking sudah dibuat. Error: {e}")

    # 2. AKSES FUNCTION
    print("\n2. AKSES FUNCTION: fn_get_total_cost_by_klien")
    klien_id_test = 'K001'
    try:
        # Query total biaya K001
        res = session.execute(text("SELECT fn_get_total_cost_by_klien(:k_id) AS total"), 
                              {"k_id": klien_id_test}).fetchone()
        print(f"Total Biaya Klien {klien_id_test}: Rp{res.total:,}")
    except Exception as e:
        print(f"Gagal akses Function. Pastikan Function sudah dibuat. Error: {e}")

    # 3. DEMO TRIGGER
    print("\n3. DEMO TRIGGER: trg_booking_status_update")
    booking_id_test = 'B999'
    try:
        # PENTING: Untuk mengaktifkan Trigger, kita harus melakukan DML (UPDATE)
        session.execute(text("UPDATE booking SET status = 'FULLY PAID' WHERE booking_id = :b_id"),
                        {"b_id": booking_id_test})
        session.commit()
        print(f"UPDATE Booking {booking_id_test} berhasil. Trigger teraktivasi.")
        
        # Baca Log Audit untuk verifikasi Trigger
        audit_log = session.execute(text("SELECT action, detail FROM booking_audit ORDER BY created_at DESC LIMIT 1")).fetchone()
        if audit_log:
            print(f"  - Log Audit: {audit_log.action}, Detail: {audit_log.detail}")
        else:
            print("  - Gagal menemukan log audit. Pastikan Trigger sudah dibuat.")
    except Exception as e:
        session.rollback()
        print(f"Gagal demonstrasi Trigger. Pastikan Trigger sudah dibuat. Error: {e}")

    # 4. DEMO STORED PROCEDURE
    print("\n4. DEMO STORED PROCEDURE: sp_delete_booking")
    booking_id_to_delete = 'B999'
    try:
        # Panggil Stored Procedure
        session.execute(text("CALL sp_delete_booking(:b_id)"), {"b_id": booking_id_to_delete})
        session.commit()
        print(f"SP berhasil dieksekusi. Booking {booking_id_to_delete} telah dihapus.")
    except Exception as e:
        session.rollback()
        print(f"❌ Gagal demonstrasi SP. Pastikan SP sudah dibuat. Error: {e}")

# 4. FUNGSI PENANGAN INTERAKTIF

def execute_crud_operation(session, EntityClass, identifier_name):
    print(f"\nOperasi CRUD pada {EntityClass.__name__}")
    print("A. Create | B. Read All | C. Update | D. Delete | R. Back")
    choice = input("Pilih operasi: ").upper()
    
    if choice == 'R':
        return
    
    entity_id = input(f"Masukkan ID {EntityClass.__name__} (mis: {'K101' if identifier_name == 'klien_id' else 'P005'}): ")

    if choice == 'B':
        get_all_entities(session, EntityClass)
        return

    if choice == 'A':
        if EntityClass == Klien:
            nama = input("Masukkan Nama Klien: ")
            _create_entity(session, Klien(klien_id=entity_id, nama_klien=nama))
        elif EntityClass == Package:
            jenis = input("Masukkan Jenis Package: ")
            _create_entity(session, Package(package_id=entity_id, jenis_package=jenis))
        elif EntityClass == Event:
            jenis = input("Masukkan Jenis Event: ")
            _create_entity(session, Event(event_id=entity_id, jenis_event=jenis))
        elif EntityClass == Staf:
            nama = input("Masukkan Nama Staf: ")
            _create_entity(session, Staf(staf_id=entity_id, staf_nama=nama))
        elif EntityClass == Vendor:
            nama = input("Nama Vendor: ")
            kategori = input("Kategori (Catering/Dekorasi): ")
            harga = input("Harga: ")
            staf_id = input("PIC Staf ID (Wajib, mis: S001): ")
            _create_entity(session, Vendor(vendor_id=entity_id, vendor_nama=nama, vendor_kategori=kategori, vendor_harga=harga, staf_id=staf_id))
        return

    # UPDATE / DELETE (memerlukan data yang sudah ada)
    entity = session.query(EntityClass).filter_by(**{identifier_name: entity_id}).first()

    if not entity:
        print(f"Data ID {entity_id} tidak ditemukan.")
        return

    if choice == 'C':
        if EntityClass == Klien:
            new_name = input("Masukkan Nama Klien baru: ")
            entity.nama_klien = new_name
            session.commit()
            print(f"Klien ID {entity_id} berhasil diupdate.")
        elif EntityClass == Package:
            new_jenis = input("Masukkan Jenis Package baru: ")
            entity.jenis_package = new_jenis
            session.commit()
            print(f"Package ID {entity_id} berhasil diupdate.")
        elif EntityClass == Event:
            new_jenis = input("Masukkan Jenis Event baru: ")
            entity.jenis_event = new_jenis
            session.commit()
            print(f"Event ID {entity_id} berhasil diupdate.")
        elif EntityClass == Staf:
            new_nama = input("Masukkan Nama Staf baru: ")
            entity.staf_nama = new_nama
            session.commit()
            print(f"Staf ID {entity_id} berhasil diupdate.")
        elif EntityClass == Vendor:
            new_harga = input("Masukkan Harga baru: ")
            entity.vendor_harga = new_harga
            session.commit()
            print(f"Vendor ID {entity_id} berhasil diupdate.")
    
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
        print("6. Akses Objek DB Lanjut (SP, Func, Trigger, View)")
        print("9. Seed Data Awal")
        print("0. Keluar")
        
        main_choice = input("Pilih menu (1-6/9/0): ")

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
        elif main_choice == '6': # <-- Panggil Demo Objek DB Lanjut
            access_advanced_objects(session)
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