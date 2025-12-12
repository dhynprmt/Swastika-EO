import os
from sqlalchemy import create_engine, Column, String, text 
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import date # Import date untuk field tanggal_booking

# ==============================================================================
# 0. KONFIGURASI DATABASE & UoW CLASS
# ==============================================================================
DATABASE_URI = "mysql+pymysql://root:wahyu%40yu11223@127.0.0.1/event_organizer_fix?charset=utf8mb4"

try:
    engine = create_engine(DATABASE_URI, echo=False)
except Exception as e:
    print(f"ERROR: Gagal membuat engine koneksi: {e}")
    print("Pastikan MySQL berjalan dan format URI benar.")
    exit()

Base = declarative_base()
Session = sessionmaker(bind=engine)

# --- Class Unit of Work (Persyaratan 3) ---
class UnitOfWork:
    def __init__(self, engine):
        self.engine = engine
        self.conn = None
        self.tx = None

    def __enter__(self):
        self.conn = self.engine.connect()
        self.tx = self.conn.begin() 
        return self.conn

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None:
            print(f"\n🚨 UoW: Terdeteksi error ({exc_type.__name__}). Melakukan ROLLBACK.")
            try:
                self.tx.rollback()
            except Exception as rollback_error:
                print(f"ERROR saat Rollback: {rollback_error}")
            finally:
                self.conn.close()
            return False 
        else:
            try:
                self.tx.commit()
                print("✅ UoW: Transaksi berhasil. Melakukan COMMIT.")
            except Exception as commit_error:
                self.tx.rollback()
                print(f"🚨 UoW: Gagal COMMIT. Melakukan ROLLBACK. Error: {commit_error}")
            finally:
                self.conn.close()
            return True

# ==============================================================================
# 1. DEFINISI MODEL (5 TABEL UTAMA)
# ==============================================================================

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
    print("--- INI SIASI ---")
    print("✅ Semua tabel dasar (Klien, Package, Event, Staf, Vendor) berhasil dibuat.")
except Exception as e:
    print(f"ERROR: Gagal membuat tabel. {e}")
    exit()

# ==============================================================================
# 2. FUNGSI DISPLAY, CRUD, CLEANUP & SEEDING
# ==============================================================================

# FUNGSI DISPLAY BOOKING KHUSUS (DIPERLUKAN UNTUK UoW)
def display_booking_summary(session, title="STATUS BOOKING SAAT INI"):
    query = text("""
        SELECT b.booking_id, k.nama_klien, b.status, b.total_biaya 
        FROM booking b
        JOIN klien k ON b.klien_id = k.klien_id
        ORDER BY b.booking_id;
    """)
    result = session.execute(query).fetchall()

    print("\n" + "="*80)
    print(f"| {title:<76} |")
    print("="*80)
    if not result:
        print("| {:<76} |".format("--- TIDAK ADA BOOKING DITEMUKAN ---"))
    else:
        # Header Tabel
        print("| {:<8} | {:<25} | {:<15} | {:<15} |".format("ID", "KLIEN", "STATUS", "BIAYA"))
        print("-" * 80)
        for row in result:
            biaya_fmt = f"Rp{int(row.total_biaya):,}" if row.total_biaya is not None else "N/A"
            print("| {:<8} | {:<25} | {:<15} | {:<15} |".format(row.booking_id, row.nama_klien, row.status, biaya_fmt))
    print("="*80)

# FUNGSI GET ALL GENERIK (DIPERBARUI)
def get_all_entities(session, EntityClass):
    data_list = session.query(EntityClass).all()
    print("\n====================================")
    print(f"📝 DAFTAR SEMUA {EntityClass.__name__.upper()} ({len(data_list)} RECORDS)")
    print("====================================")
    if not data_list:
        print("--- TIDAK ADA DATA DITEMUKAN ---")
    for data in data_list:
        print(data)
    print("====================================")

# FUNGSI BANTU CLEANUP RELASI (Wajib untuk DELETE Klien)
def cleanup_klien_relations(session, klien_id):
    booking_ids_to_delete = session.execute(
        text("SELECT booking_id FROM booking WHERE klien_id = :k_id"),
        {"k_id": klien_id}
    ).fetchall()
    
    if not booking_ids_to_delete:
        return 

    print("---------------------------------")
    print(f"🗑️ Membersihkan {len(booking_ids_to_delete)} booking terkait...")
    
    for (b_id,) in booking_ids_to_delete:
        session.execute(text("DELETE FROM booking_vendor WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking_staf WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking WHERE booking_id = :b_id"), {"b_id": b_id})
        
    session.commit()
    print("✅ Pembersihan Booking Selesai.")
    print("---------------------------------")

# FUNGSI CRUD DASAR
def _create_entity(session, entity):
    try:
        session.add(entity)
        session.commit()
        print(f"✅ Data baru dibuat: {entity}")
    except Exception as e:
        session.rollback()
        print(f"❌ Gagal membuat data. Pastikan Foreign Key valid. Error: {e}")

def _delete_entity(session, entity, entity_id):
    if entity:
        if isinstance(entity, Klien):
            print(f"  > Memulai pembersihan relasi untuk Klien ID: {entity_id}")
            cleanup_klien_relations(session, entity_id)

        try:
            session.delete(entity)
            session.commit()
            print(f"❌ Data {entity.__class__.__name__} ID {entity_id} berhasil dihapus.")
        except Exception as e:
            session.rollback()
            print(f"❌ GAGAL HAPUS: Pelanggaran Foreign Key. Error: {e}")
    else:
        print(f"Data ID {entity_id} tidak ditemukan.")

def seed_all_data(session):
    print("\nMenambahkan data awal...")

    # Data Klien, Package, Event, Staf, Vendor (Disingkat)
    klien_data = [("K001", "Andi Wijaya"), ("K002", "Sari Lestari"), ("K003", "Putu Adi"), ("K007", "Kadek Aria"), ("K099", "Klien Uji Coba")]
    package_data = [("P001", "Diamond"), ("P002", "Gold"), ("P003", "Silver"), ("P004", "Bronze")]
    event_data = [("E001", "Pernikahan"), ("E002", "Seminar"), ("E005", "Gathering")]
    staf_data = [("S001", "Budi"), ("S002", "Sinta"), ("S003", "Rina"), ("S009", "Danvi")]
    vendor_data = [
        ("V011", "Catering A", "Catering", "15000000", "S001"), ("V031", "Sound A", "Sound System", "5000000", "S003"),
    ]
    
    for id, nama in klien_data:
        if not session.query(Klien).filter_by(klien_id=id).first():
            _create_entity(session, Klien(klien_id=id, nama_klien=nama))
    for id, jenis in package_data:
        if not session.query(Package).filter_by(package_id=id).first():
            _create_entity(session, Package(package_id=id, jenis_package=jenis))
    for id, jenis in event_data:
        if not session.query(Event).filter_by(event_id=id).first():
            _create_entity(session, Event(event_id=id, jenis_event=jenis))
    for id, nama in staf_data:
        if not session.query(Staf).filter_by(staf_id=id).first():
            _create_entity(session, Staf(staf_id=id, staf_nama=nama))
    for id, nama, kategori, harga, pic_id in vendor_data:
        if not session.query(Vendor).filter_by(vendor_id=id).first():
            _create_entity(session, Vendor(vendor_id=id, vendor_nama=nama, vendor_kategori=kategori, vendor_harga=harga, staf_id=pic_id))
    
    # Insert Data Booking (Agar Menu 6 dan UoW bisa diuji)
    try:
        session.execute(text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, total_biaya) VALUES ('B001', 'K001', 'E001', 'P001', :tgl, 'FULLY PAID', 75000000), ('B006', 'K001', 'E005', 'P004', :tgl2, 'UNPAID', 13000000)"), {"tgl": date(2025, 9, 1), "tgl2": date(2025, 9, 18)})
        session.execute(text("INSERT INTO booking_staf (booking_id, staf_id) VALUES ('B001', 'S001'), ('B006', 'S009')"))
        session.execute(text("INSERT INTO booking_vendor (booking_id, vendor_id) VALUES ('B001', 'V011'), ('B006', 'V031')"))
        session.commit()
        print("✅ Data Booking B001 & B006 berhasil di-seed.")
    except Exception as e:
        session.rollback()
        print(f"⚠️ Gagal Seed Booking. Mungkin sudah ada. Error: {e}")

# ==============================================================================
# 3. AKSES LANJUT DAN UNIT OF WORK FUNCTIONS
# ==============================================================================

def access_advanced_objects(session):
    # ... (Logika Persyaratan 2)
    print("\n--- DEMO OBJEK DATABASE LANJUTAN ---")
    
    klien_id_test = input("Masukkan Klien ID untuk uji Function/View (mis: K001): ").upper()
    booking_id_test = input("Masukkan Booking ID untuk uji Trigger (mis: B001): ").upper()
    new_status = input(f"Masukkan Status Baru untuk Booking {booking_id_test} (mis: REVISED): ").upper()

    print("\n--- 1. VIEW & FUNCTION ---")
    try:
        # Perbaikan View (membuat booking_audit jika belum ada)
        session.execute(text("CREATE TABLE IF NOT EXISTS booking_audit (id INT AUTO_INCREMENT PRIMARY KEY, booking_id CHAR(4), action VARCHAR(50), detail TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"))
        
        # View
        res_view = session.execute(text("SELECT booking_id, nama_klien, status FROM v_booking_summary WHERE klien_id = :k_id LIMIT 1"),
                              {"k_id": klien_id_test}).fetchone()
        
        # Function
        res_func = session.execute(text("SELECT fn_get_total_cost_by_klien(:k_id) AS total"), {"k_id": klien_id_test}).fetchone()

        print(f"📋 VIEW (Ringkasan): Booking ID {res_view.booking_id} oleh {res_view.nama_klien}")
        print(f"💰 FUNCTION (Total Biaya): Rp{res_func.total:,}")
    except Exception as e:
        print(f"❌ Gagal View/Function. Pastikan View/Function sudah dibuat di SQL. Error: {e}")

    # 3. DEMO TRIGGER
    print("\n--- 3. DEMO TRIGGER ---")
    try:
        session.execute(text("UPDATE booking SET status = :new_status WHERE booking_id = :b_id"),
                        {"b_id": booking_id_test, "new_status": new_status})
        session.commit()
        
        audit_log = session.execute(text("SELECT action, detail FROM booking_audit ORDER BY created_at DESC LIMIT 1")).fetchone()
        print(f"✨ UPDATE Booking {booking_id_test} berhasil. Trigger Aktif.")
        if audit_log:
            print(f"   - Log Audit: {audit_log.action} | Detail: {audit_log.detail}")
    except Exception as e:
        session.rollback()
        print(f"❌ Gagal Trigger. Pastikan Trigger dan Booking ID valid. Error: {e}")
        
# --- FUNGSI TRANSAKSI UNIT OF WORK ---

def delete_booking_transaction(engine, booking_id):
    print(f"\n[Mencoba menghapus Booking {booking_id} menggunakan UoW (DELETE)...]")
    
    with UnitOfWork(engine) as conn:
        check = conn.execute(
            text("SELECT booking_id FROM booking WHERE booking_id = :id FOR UPDATE"), 
            {"id": booking_id}
        ).fetchone()

        if check is None:
            raise ValueError(f"Booking ID {booking_id} tidak ditemukan. Rollback Otomatis.")
        
        print(f"  + Booking {booking_id} ditemukan. Memanggil SP...")
        conn.execute(text("CALL sp_delete_booking(:p_id)"), {"p_id": booking_id})
        print("  + Operasi DELETE dalam UoW berhasil.")

def create_full_booking_transaction(engine, booking_id, klien_id, event_id, package_id, staf_id, vendor_id):
    print(f"\n[Mencoba membuat Booking {booking_id} menggunakan UoW (CREATE)...]")
    
    with UnitOfWork(engine) as conn:
        conn.execute(
            text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, total_biaya) VALUES (:b_id, :k_id, :e_id, :p_id, CURDATE(), 'UNPAID', 5000000)"),
            {"b_id": booking_id, "k_id": klien_id, "e_id": event_id, "p_id": package_id}
        )
        print(f"  + Berhasil INSERT ke tabel booking.")
        conn.execute(text("INSERT INTO booking_staf (booking_id, staf_id) VALUES (:b_id, :s_id)"), {"b_id": booking_id, "s_id": staf_id})
        print(f"  + Berhasil INSERT ke tabel booking_staf.")
        conn.execute(text("INSERT INTO booking_vendor (booking_id, vendor_id) VALUES (:b_id, :v_id)"), {"b_id": booking_id, "v_id": vendor_id})
        print(f"  + Berhasil INSERT ke tabel booking_vendor.")
        print("  + Semua operasi CREATE dalam UoW berhasil.")

def demo_unit_of_work_delete_entry():
    booking_id_to_delete = input("Masukkan Booking ID yang akan dihapus (mis: B006): ").upper()
    try:
        delete_booking_transaction(engine, booking_id_to_delete)
    except Exception as e:
        print(f"Transaksi gagal total. Error: {e}")

def demo_unit_of_work_create_entry():
    booking_id_new = input("Masukkan ID Booking baru (mis: B100): ").upper()
    print("\n--- Masukkan Kunci Relasi (Pastikan ID ada di tabel Master) ---")
    klien_id = input("Klien ID (mis: K001): ").upper()
    event_id = input("Event ID (mis: E001): ").upper()
    package_id = input("Package ID (mis: P001): ").upper()
    staf_id = input("Staf ID PIC (mis: S001): ").upper()
    vendor_id = input("Vendor ID (mis: V011): ").upper()
    
    try:
        create_full_booking_transaction(engine, booking_id_new, klien_id, event_id, package_id, staf_id, vendor_id)
    except Exception as e:
        print(f"Transaksi CREATE gagal total. Error: {e}")
        
def demo_unit_of_work_display(demo_func):
    session = Session()
    print("\n" + "="*80)
    print("|          KONDISI DATABASE SEBELUM TRANSAKSI UoW          |")
    display_booking_summary(session)
    
    # Panggil fungsi demo (CREATE atau DELETE)
    demo_func()

    print("\n" + "="*80)
    print("|          KONDISI DATABASE SETELAH TRANSAKSI UoW          |")
    display_booking_summary(session)
    print("="*80)
    session.close()

# ==============================================================================
# 4. FUNGSI PENANGAN INTERAKTIF
# ==============================================================================

def execute_crud_operation(session, EntityClass, identifier_name):
    # ... (Logika CRUD tetap sama)
    print(f"\nOperasi CRUD pada {EntityClass.__name__}")
    print("A. Create | B. Read All | C. Update | D. Delete | R. Back")
    choice = input("Pilih operasi: ").upper()
    
    if choice == 'R':
        return
    
    # UPDATE / DELETE memerlukan ID yang sudah ada. CREATE memerlukan ID baru.
    if choice in ('C', 'D'):
        entity_id = input(f"Masukkan ID {EntityClass.__name__} yang sudah ada: ").upper()
    elif choice == 'A':
        entity_id = input(f"Masukkan ID {EntityClass.__name__} baru: ").upper()
    else:
        entity_id = None # Untuk Read All

    # Logic untuk B (Read All)
    if choice == 'B':
        get_all_entities(session, EntityClass)
        return
    
    # Logic untuk A, C, D
    if choice in ('A', 'C', 'D'):
        # Logika CREATE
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
                staf_id = input("PIC Staf ID (Wajib, mis: S001): ").upper()
                _create_entity(session, Vendor(vendor_id=entity_id, vendor_nama=nama, vendor_kategori=kategori, vendor_harga=harga, staf_id=staf_id))
            return
        
        # Logika UPDATE / DELETE (Memerlukan objek yang sudah ada)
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
            elif EntityClass == Event:
                new_jenis = input("Masukkan Jenis Event baru: ")
                entity.jenis_event = new_jenis
                session.commit()
                print(f"✨ Event ID {entity_id} berhasil diupdate.")
            elif EntityClass == Staf:
                new_nama = input("Masukkan Nama Staf baru: ")
                entity.staf_nama = new_nama
                session.commit()
                print(f"✨ Staf ID {entity_id} berhasil diupdate.")
            elif EntityClass == Vendor:
                new_harga = input("Masukkan Harga baru: ")
                entity.vendor_harga = new_harga
                session.commit()
                print(f"✨ Vendor ID {entity_id} berhasil diupdate.")
        
        elif choice == 'D':
            _delete_entity(session, entity, entity_id)

def start_application():
    session = Session()

    while True:
        print("\n========================================================")
        print("APLIKASI DAL SWASTIKA EVENT ORGANIZER | PROYEK FINAL")
        print("========================================================")
        print("1. Kelola Klien")
        print("2. Kelola Package")
        print("3. Kelola Event")
        print("4. Kelola Staf")
        print("5. Kelola Vendor")
        print("6. Akses Objek DB Lanjut (View, Func, Trigger, SP)")
        print("7. Transaksi UoW: Hapus Booking Aman (DELETE)")
        print("8. Transaksi UoW: Buat Booking Lengkap (CREATE)")
        print("9. Seed Data Awal")
        print("0. Keluar")
        
        main_choice = input("Pilih menu (1-9/0): ")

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
        elif main_choice == '6':
            access_advanced_objects(session)
        elif main_choice == '7':
            demo_unit_of_work_display(demo_unit_of_work_delete_entry)
        elif main_choice == '8':
            demo_unit_of_work_display(demo_unit_of_work_create_entry)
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