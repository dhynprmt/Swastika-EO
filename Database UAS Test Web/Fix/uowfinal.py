import os
from sqlalchemy import create_engine, Column, String, text 
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import date 
import random
import string
from decimal import Decimal

# 0. KONFIGURASI DATABASE & UoW CLASS

# Ganti dengan konfigurasi database Anda
DATABASE_URI = "mysql+pymysql://root:@127.0.0.1/event_organizer?charset=utf8mb4"

try:
    engine = create_engine(DATABASE_URI, echo=False)
except Exception as e:
    print(f"ERROR: Gagal membuat engine koneksi: {e}")
    print("Pastikan MySQL berjalan dan format URI benar.")
    exit()

Base = declarative_base()
Session = sessionmaker(bind=engine)

# Class Unit of Work (Persyaratan 3) 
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
            print(f"\nUoW: Terdeteksi error ({exc_type.__name__}). Melakukan ROLLBACK.")
            try: self.tx.rollback()
            except Exception as rollback_error: print(f"ERROR saat Rollback: {rollback_error}")
            finally: self.conn.close()
            return False 
        else:
            try:
                self.tx.commit()
                print("UoW: Transaksi berhasil. Melakukan COMMIT.")
            except Exception as commit_error:
                self.tx.rollback()
                print(f"UoW: Gagal COMMIT. Melakukan ROLLBACK. Error: {commit_error}")
            finally: self.conn.close()
            return True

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
    # PERBAIKAN: Mengubah parameter 'selfself' menjadi 'self'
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
    print("Semua tabel dasar (Klien, Package, Event, Staf, Vendor) berhasil dibuat.")
except Exception as e:
    print(f"ERROR: Gagal membuat tabel. {e}")
    exit()

# 2. FUNGSI UTILITY & CRUD GENERIK

def generate_id(session, prefix, length=3):
    col_map = {'K': 'klien_id', 'B': 'booking_id', 'P': 'package_id', 'E': 'event_id', 'S': 'staf_id', 'V': 'vendor_id'}
    table_map = {'K': 'klien', 'B': 'booking', 'P': 'package', 'E': 'event', 'S': 'staf', 'V': 'vendor'}
    id_column = col_map.get(prefix)
    table_name = table_map.get(prefix)
    if not id_column or not table_name: return f'{prefix}000'

    while True:
        random_chars = ''.join(random.choices(string.digits, k=length))
        new_id = prefix + random_chars
        
        check_query = text(f"SELECT {id_column} FROM {table_name} WHERE {id_column} = :id")
        
        if session.execute(check_query, {"id": new_id}).fetchone() is None:
            return new_id

def generate_new_klien_id(session):
    try:
        max_id_result = session.execute(text("SELECT MAX(klien_id) FROM klien WHERE klien_id LIKE 'K%'")).scalar()
        
        if max_id_result and max_id_result[1:].isdigit():
            current_num = int(max_id_result[1:])
        else:
            current_num = 0
            
        new_num = current_num + 1
        return f"K{new_num:03}" 
    except Exception as e:
        return "K99X" 

def find_available_staf(session, event_date):
    query = text("""
        SELECT s.staf_id, s.staf_nama FROM staf s
        LEFT JOIN booking_staf bs ON s.staf_id = bs.staf_id
        LEFT JOIN booking b ON bs.booking_id = b.booking_id AND b.tanggal_booking = :event_date
        WHERE b.booking_id IS NULL 
        GROUP BY s.staf_id
        LIMIT 1
    """)
    return session.execute(query, {"event_date": event_date}).fetchone()

def calculate_total_price(session, package_id, vendor_ids):
    PROFIT_MARGIN_RATE = Decimal('0.20') 
    
    vendor_costs_query = text("SELECT vendor_harga FROM vendor WHERE vendor_id IN :v_ids")
    vendor_results = session.execute(vendor_costs_query, {"v_ids": tuple(vendor_ids)}).fetchall() 
    
    package_cost_query = text("""
        SELECT 
        (CASE T1.jenis_package
            WHEN 'Diamond' THEN 50000000
            WHEN 'Gold' THEN 25000000
            WHEN 'Silver' THEN 10000000
            WHEN 'Bronze' THEN 5000000
            ELSE 1000000 END) AS package_base_price
        FROM package T1 WHERE T1.package_id = :p_id
    """)
    package_result = session.execute(package_cost_query, {"p_id": package_id}).fetchone()
    
    if not package_result: return Decimal('0')

    total_vendor_cost = sum(Decimal(row.vendor_harga) for row in vendor_results)
    package_cost = Decimal(package_result.package_base_price) 
    
    subtotal = total_vendor_cost + package_cost
    profit = subtotal * PROFIT_MARGIN_RATE
    total_price = subtotal + profit
    
    return total_price.quantize(Decimal('1'))

def get_all_entities(session, EntityClass):
    data_list = session.query(EntityClass).all()
    print("\n====================================")
    print(f"DAFTAR SEMUA {EntityClass.__name__.upper()} ({len(data_list)} RECORDS)")
    print("====================================")
    if not data_list:
        print(" ADA DATA DITEMUKAN")
    for data in data_list:
        print(data)
    print("====================================")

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
        print("| {:<8} | {:<25} | {:<15} | {:<15} |".format("ID", "KLIEN", "STATUS", "BIAYA"))
        print("-" * 80)
        for row in result:
            biaya_fmt = f"Rp{int(row.total_biaya):,}" if row.total_biaya is not None else "N/A"
            print("| {:<8} | {:<25} | {:<15} | {:<15} |".format(row.booking_id, row.nama_klien, row.status, biaya_fmt))
    print("="*80)

def get_entity_id(session, EntityClass, prompt):
    while True:
        get_all_entities(session, EntityClass)
        entity_id = input(prompt).upper()
        
        table_name = EntityClass.__tablename__
        id_column = f'{table_name}_id'
        
        check_query = text(f"SELECT 1 FROM {table_name} WHERE {id_column} = :id")
        exists = session.execute(check_query, {"id": entity_id}).fetchone()
        
        if exists:
            return entity_id
        else:
            print(f"ID {entity_id} tidak ditemukan di tabel {table_name}. Coba lagi.")
            if input("Kembali ke menu (Y/N)? ").upper() == 'Y':
                return None
            
# FUNGSI CRUD DASAR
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

def cleanup_klien_relations(session, klien_id):
    booking_ids_to_delete = session.execute(
        text("SELECT booking_id FROM booking WHERE klien_id = :k_id"), {"k_id": klien_id}
    ).fetchall()
    
    if not booking_ids_to_delete: return 

    print("---------------------------------")
    print(f"Membersihkan {len(booking_ids_to_delete)} booking terkait...")
    
    for (b_id,) in booking_ids_to_delete:
        session.execute(text("DELETE FROM booking_vendor WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking_staf WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking WHERE booking_id = :b_id"), {"b_id": b_id})
        
    session.commit()
    print("Pembersihan Booking Selesai.")
    print("---------------------------------")

# FUNGSI UNTUK MENAMPILKAN DETAIL BOOKING (Permintaan User)
def display_all_bookings(session):
    # Query utama untuk mengambil data booking
    bookings = session.execute(text("""
        SELECT 
            b.booking_id, k.nama_klien, e.jenis_event, p.jenis_package,
            b.tanggal_booking, b.total_biaya, b.status, b.catatan
        FROM booking b
        JOIN klien k ON b.klien_id = k.klien_id
        JOIN event e ON b.event_id = e.event_id
        JOIN package p ON b.package_id = p.package_id
        ORDER BY b.tanggal_booking DESC
    """)).fetchall()

    print("\n" + "="*100)
    print("|                          DETAIL SEMUA BOOKING SWASTIKA EO                          |")
    print("="*100)

    if not bookings:
        print("| {:<96} |".format("--- TIDAK ADA BOOKING DITEMUKAN ---"))
        print("="*100)
        return

    for idx, b in enumerate(bookings):
        # Mengambil Staf untuk Booking ini
        staf_query = text("""
            SELECT s.staf_nama FROM booking_staf bs
            JOIN staf s ON bs.staf_id = s.staf_id
            WHERE bs.booking_id = :b_id
        """)
        staf_results = session.execute(staf_query, {"b_id": b.booking_id}).fetchall()
        staf_list = [row.staf_nama for row in staf_results]

        # Mengambil Vendor untuk Booking ini
        vendor_query = text("""
            SELECT v.vendor_nama, v.vendor_kategori FROM booking_vendor bv
            JOIN vendor v ON bv.vendor_id = v.vendor_id
            WHERE bv.booking_id = :b_id
        """)
        vendor_results = session.execute(vendor_query, {"b_id": b.booking_id}).fetchall()
        vendor_list = [f"{row.vendor_nama} ({row.vendor_kategori})" for row in vendor_results]

        print(f"\n--- BOOKING #{idx+1} | ID: {b.booking_id} ---")
        print(f"| Klien: {b.nama_klien}")
        print(f"| Event: {b.jenis_event} ({b.tanggal_booking}) di {b.catatan}") # Menggunakan catatan untuk menampilkan lokasi/detail
        print(f"| Package: {b.jenis_package}")
        print(f"| Total Biaya: Rp{int(b.total_biaya):,}")
        print(f"| Status Pembayaran: **{b.status}**")
        print(f"| Staf Ditugaskan: {', '.join(staf_list) if staf_list else 'Belum ada staf'}")
        print(f"| Vendor Dipilih: {', '.join(vendor_list) if vendor_list else 'Belum ada vendor'}")
        
    print("\n" + "="*100)


# FUNGSI PROSES BISNIS UTAMA (MENU A)
def handle_new_customer(session, engine):
    print("\n=============================================")
    print("| A. PENDAFTARAN PELANGGAN BARU & BOOKING |")
    print("=============================================")
    
    # 1. Input Data Klien Baru (Nama & ID Otomatis)
    klien_nama = input("1. Masukkan Nama Anda: ")
    klien_id_new = generate_new_klien_id(session) 
    
    # 2. Input Tanggal Event
    date_str = input("2. Masukkan Tanggal Event (YYYY-MM-DD, mis: 2025-12-25): ")
    try:
        event_date = date.fromisoformat(date_str)
    except ValueError:
        print("Format tanggal tidak valid.")
        return
        
    # 3. INPUT MULTI-VENDOR MANUAL
    print("\n3. PILIH VENDOR YANG DIBUTUHKAN (Multi-Select)")
    vendor_ids_only = [] 
    
    while True:
        if not vendor_ids_only:
             get_all_entities(session, Vendor)
        
        vid = input(f"    Masukkan ID Vendor ke-{len(vendor_ids_only) + 1} (Ketik 'S' untuk Selesai): ").upper()
        if vid == 'S': break
        
        vendor_check = session.query(Vendor.vendor_id).filter(Vendor.vendor_id == vid).scalar()
        if not vendor_check:
             print("Vendor ID tidak valid atau tidak terdaftar. Coba lagi.")
             continue
             
        # Query untuk mendapatkan nama klien jika vendor sudah dibooking
        booking_info = session.execute(text("""
            SELECT k.nama_klien, b.booking_id FROM booking_vendor bv 
            JOIN booking b ON bv.booking_id = b.booking_id 
            JOIN klien k ON b.klien_id = k.klien_id
            WHERE bv.vendor_id = :vid AND b.tanggal_booking = :tgl
        """), {"vid": vid, "tgl": event_date}).fetchone()
        
        if booking_info:
            booked_client_name = booking_info.nama_klien
            booked_booking_id = booking_info.booking_id
            print(f"MOHON MAAF. Vendor {vid} sudah dibooking oleh {booked_client_name} (Booking ID: {booked_booking_id}) pada tanggal {event_date}.")
            continue
            
        vendor_ids_only.append(vid)
        print(f"Vendor {vid} ditambahkan. Total: {len(vendor_ids_only)}")

    if not vendor_ids_only:
        print("Minimal harus memilih satu vendor. Transaksi dibatalkan.")
        return
    
    # 4. PENENTUAN STAF (SEMUA PIC VENDOR) OTOMATIS
    # Mengambil semua staf_id dan nama yang bertanggung jawab atas vendor yang dipilih (DISTINCT)
    vendor_pic_results = session.execute(
        text("SELECT DISTINCT s.staf_id, s.staf_nama FROM vendor v JOIN staf s ON v.staf_id = s.staf_id WHERE vendor_id IN :v_ids"), 
        {"v_ids": tuple(vendor_ids_only)}
    ).fetchall()
    
    unique_staf_ids = [row.staf_id for row in vendor_pic_results]
    staf_nama_list = [row.staf_nama for row in vendor_pic_results]
    
    print(f"\n 4. Staf yang Bertugas (sesuai Vendor):")
    for nama, id in zip(staf_nama_list, unique_staf_ids):
         print(f"    - {nama} ({id})")

    if not unique_staf_ids:
         print("FATAL ERROR: Tidak ada staf yang terhubung dengan vendor yang dipilih. Transaksi dibatalkan.")
         return

    # 5. Input Kebutuhan Relasi Master
    event_id = get_entity_id(session, Event, "5. Pilih ID Jenis Event: ")
    if not event_id: return

    package_id = get_entity_id(session, Package, "6. Pilih ID Package: ")
    if not package_id: return
        
    # 7. HITUNG TOTAL HARGA & INPUT DP (Logic Pembayaran Baru)
    total_price = calculate_total_price(session, package_id, vendor_ids_only)
    booking_id_new = generate_id(session, 'B')
    
    print("\n7. DETAIL PEMBAYARAN")
    print(f"TOTAL HARGA KESELURUHAN: Rp{total_price:,.0f}")
    
    # LOGIC PEMBAYARAN (A/B/C)
    DP_HALF_RATE = Decimal('0.50')
    dp_half_amount = total_price * DP_HALF_RATE

    print("    Pilih Opsi Pembayaran:")
    print(f"    A. Belum Bayar DP (Rp0) -> Status: UNPAID")
    print(f"    B. Bayar DP 50% (Rp{dp_half_amount:,.0f}) -> Status: PARTIALLY PAID")
    print(f"    C. Bayar Lunas (Rp{total_price:,.0f}) -> Status: FULLY PAID")
    
    payment_choice = input("    Pilih (A/B/C): ").upper()

    # Menentukan DP Amount dan Status
    if payment_choice == 'B':
        dp_amount = dp_half_amount
        status = 'PARTIALLY PAID'
        catatan = f"DP 50% dibayar ({dp_amount:,.0f})"
    elif payment_choice == 'C':
        dp_amount = total_price
        status = 'FULLY PAID'
        catatan = f"Full payment via transfer ({dp_amount:,.0f})"
    else: 
        dp_amount = Decimal('0')
        status = 'UNPAID'
        catatan = 'Menunggu pembayaran'
        
    # 8. KONFIRMASI AKHIR
    print("\nKONFIRMASI AKHIR TRANSAKSI")
    print(f"Pelanggan ID: {klien_id_new} ({klien_nama})")
    print(f"Jumlah Staf Bertugas: {len(unique_staf_ids)} orang")
    print(f"Staf yang Mendampingi: {', '.join(staf_nama_list)}") # Tampilkan nama staf di konfirmasi akhir
    print(f"Status Booking: {status} | DP Dibayar: Rp{dp_amount:,.0f}")
    
    confirm = input("Lanjutkan transaksi (Y/N)? ").upper()
    
    if confirm == 'Y':
        try:
            # UoW: INSERT 4 TABLES SECARA ATOMIK
            with UnitOfWork(engine) as conn:
                # 1. CREATE Klien
                conn.execute(text("INSERT INTO klien (klien_id, nama_klien) VALUES (:k_id, :k_nama)"),
                             {"k_id": klien_id_new, "k_nama": klien_nama})
                
                # 2. CREATE Booking
                conn.execute(text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, catatan, total_biaya) VALUES (:b_id, :k_id, :e_id, :p_id, :tgl, :status, :catatan, :price)"),
                             {"b_id": booking_id_new, "k_id": klien_id_new, "e_id": event_id, "p_id": package_id, "tgl": event_date, "price": total_price, "status": status, "catatan": catatan})
                
                # 3. CREATE Booking_Staf (Semua PIC Vendor unik)
                unique_staf_list = [{'b_id': booking_id_new, 's_id': s_id} for s_id in unique_staf_ids]

                conn.execute(text("INSERT INTO booking_staf (booking_id, staf_id) VALUES (:b_id, :s_id)"), unique_staf_list) 
                
                # 4. CREATE Booking_Vendor (Multi-Vendor)
                all_vendor_rel = [{'b_id': booking_id_new, 'v_id': vd} for vd in vendor_ids_only]
                conn.execute(text("INSERT INTO booking_vendor (booking_id, vendor_id) VALUES (:b_id, :v_id)"), all_vendor_rel)

                print("\n  + Semua data (Klien, Booking, Relasi) berhasil dibuat.")
            
            print(f"\nTRANSAKSI PENDAFTARAN SUKSES! Booking ID: {booking_id_new} | Status Pembayaran: {status}")
            print(f"Staf yang bertugas untuk event ini: {', '.join(staf_nama_list)}") # Tampilkan lagi setelah sukses
            
        except Exception as e:
            print(f"\nTRANSAKSI GAGAL! Database dikembalikan ke kondisi awal. Error: {e}")

# FUNGSI AKSES LANJUT & UoW LOGIC

def access_advanced_objects(session):
    print("\nDEMO OBJEK DATABASE LANJUTAN")
    
    klien_id_test = input("Masukkan Klien ID untuk uji Function/View (mis: K001): ").upper()
    booking_id_test = input("Masukkan Booking ID untuk uji Trigger (mis: B001): ").upper()
    new_status = input(f"Masukkan Status Baru untuk Booking {booking_id_test} (mis: REVISED): ").upper()

    print("\n1. VIEW & FUNCTION")
    try:
        session.execute(text("CREATE TABLE IF NOT EXISTS booking_audit (id INT AUTO_INCREMENT PRIMARY KEY, booking_id CHAR(4), action VARCHAR(50), detail TEXT, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"))
        
        res_view = session.execute(text("SELECT booking_id, nama_klien, status FROM v_booking_summary WHERE klien_id = :k_id LIMIT 1"),
                                 {"k_id": klien_id_test}).fetchone()
        
        res_func = session.execute(text("SELECT fn_get_total_cost_by_klien(:k_id) AS total"), {"k_id": klien_id_test}).fetchone()

        print(f"VIEW (Ringkasan): Booking ID {res_view.booking_id} oleh {res_view.nama_klien}")
        print(f"FUNCTION (Total Biaya): Rp{res_func.total:,}")
    except Exception as e:
        print(f"Gagal View/Function. Pastikan View/Function sudah dibuat di SQL. Error: {e}")

    print("\n3. DEMO TRIGGER")
    try:
        session.execute(text("UPDATE booking SET status = :new_status WHERE booking_id = :b_id"),
                         {"b_id": booking_id_test, "new_status": new_status})
        session.commit()
        
        audit_log = session.execute(text("SELECT action, detail FROM booking_audit ORDER BY created_at DESC LIMIT 1")).fetchone()
        print(f"UPDATE Booking {booking_id_test} berhasil. Trigger Aktif.")
        if audit_log:
            print(f"    - Log Audit: {audit_log.action} | Detail: {audit_log.detail}")
    except Exception as e:
        session.rollback()
        print(f"Gagal Trigger. Pastikan Trigger dan Booking ID valid. Error: {e}")
        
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
            text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, catatan, total_biaya) VALUES (:b_id, :k_id, :e_id, :p_id, CURDATE(), 'UNPAID', 'Uji Coba', 5000000)"),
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
    print("|           KONDISI DATABASE SEBELUM TRANSAKSI UoW             |")
    display_booking_summary(session)
    
    demo_func()

    print("\n" + "="*80)
    print("|           KONDISI DATABASE SETELAH TRANSAKSI UoW             |")
    display_booking_summary(session)
    print("="*80)
    session.close()

# FUNGSI LAIN YANG DIPERLUKAN UNTUK UoW DAN SEEDING
def seed_all_data(session):
    print("\nMenambahkan data awal...")

    klien_data = [("K001", "Andi Wijaya"), ("K002", "Sari Lestari"), ("K003", "Putu Adi"), ("K007", "Kadek Aria"), ("K099", "Klien Uji Coba")]
    package_data = [("P001", "Diamond"), ("P002", "Gold"), ("P003", "Silver"), ("P004", "Bronze")]
    event_data = [("E001", "Pernikahan"), ("E002", "Seminar"), ("E005", "Gathering")]
    staf_data = [("S001", "Budi"), ("S002", "Sinta"), ("S003", "Rina"), ("S009", "Danvi")]
    vendor_data = [
        ("V011", "Catering A", "Catering", "15000000", "S001"), ("V031", "Sound A", "Sound System", "5000000", "S003"), ("V021", "Dekorasi A", "Dekorasi", "10000000", "S002")
    ]
    
    with Session() as s: # Menggunakan sesi lokal untuk seeding
        for id, nama in klien_data:
            if not s.query(Klien).filter_by(klien_id=id).first():
                 s.add(Klien(klien_id=id, nama_klien=nama))
        for id, jenis in package_data:
            if not s.query(Package).filter_by(package_id=id).first():
                 s.add(Package(package_id=id, jenis_package=jenis))
        for id, jenis in event_data:
            if not s.query(Event).filter_by(event_id=id).first():
                 s.add(Event(event_id=id, jenis_event=jenis))
        for id, nama in staf_data:
            if not s.query(Staf).filter_by(staf_id=id).first():
                 s.add(Staf(staf_id=id, staf_nama=nama))
        for id, nama, kategori, harga, pic_id in vendor_data:
            if not s.query(Vendor).filter_by(vendor_id=id).first():
                 s.add(Vendor(vendor_id=id, vendor_nama=nama, vendor_kategori=kategori, vendor_harga=harga, staf_id=pic_id))
        
        try:
             s.commit()
             print("Data Master berhasil di-seed.")
        except Exception as e:
             s.rollback()
             print(f"Gagal Seed Data Master: {e}")

        # Insert Data Booking
        try:
            s.execute(text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, catatan, total_biaya) VALUES ('B001', 'K001', 'E001', 'P001', :tgl, 'FULLY PAID', 'Hotel Singaraja', 75000000), ('B006', 'K001', 'E005', 'P004', :tgl2, 'UNPAID', 'Kantor Buleleng', 13000000)"), {"tgl": date(2025, 9, 1), "tgl2": date(2025, 9, 18)})
            s.execute(text("INSERT INTO booking_staf (booking_id, staf_id) VALUES ('B001', 'S001'), ('B006', 'S009')"))
            s.execute(text("INSERT INTO booking_vendor (booking_id, vendor_id) VALUES ('B001', 'V011'), ('B006', 'V031')"))
            s.commit()
            print("Data Booking B001 & B006 berhasil di-seed.")
        except Exception as e:
            s.rollback()
            print(f"Gagal Seed Booking. Mungkin sudah ada. Error: {e}")


# FUNGSI MASTER MENU HANDLERS
def handle_master_menu(session):
    while True:
        print("\nB. KELOLA DATA MASTER & TRANSAKSI TEKNIS")
        print("1. Kelola Klien")
        print("2. Kelola Package")
        print("3. Kelola Event")
        print("4. Kelola Staf")
        print("5. Kelola Vendor")
        print("6. Akses Objek DB Lanjut (View, Func, Trigger, SP)")
        print("7. Transaksi UoW: Hapus Booking Aman (DELETE)")
        print("8. Transaksi UoW: Buat Booking Lengkap (CREATE MANUAL)")
        print("9. Seed Data Awal")
        print("R. Kembali ke Menu Utama")

        choice = input("Pilih operasi (1-9/R): ").upper()

        if choice == '1': execute_crud_operation(session, Klien, 'klien_id')
        elif choice == '2': execute_crud_operation(session, Package, 'package_id')
        elif choice == '3': execute_crud_operation(session, Event, 'event_id')
        elif choice == '4': execute_crud_operation(session, Staf, 'staf_id')
        elif choice == '5': execute_crud_operation(session, Vendor, 'vendor_id')
        elif choice == '6': access_advanced_objects(session)
        elif choice == '7': demo_unit_of_work_display(demo_unit_of_work_delete_entry)
        elif choice == '8': demo_unit_of_work_display(demo_unit_of_work_create_entry)
        elif choice == '9': seed_all_data(session)
        elif choice == 'R': break
        else: print("Pilihan tidak valid.")

def execute_crud_operation(session, EntityClass, identifier_name):
    print(f"\nOperasi CRUD pada {EntityClass.__name__}")
    print("A. Create | B. Read All | C. Update | D. Delete | R. Back")
    choice = input("Pilih operasi: ").upper()
    
    if choice == 'R': return
    
    if choice == 'A' and EntityClass == Klien:
        entity_id = generate_new_klien_id(session)
    elif choice == 'A':
        entity_id = input(f"Masukkan ID {EntityClass.__name__} baru: ").upper()
    elif choice in ('C', 'D'):
        entity_id = input(f"Masukkan ID {EntityClass.__name__} yang sudah ada: ").upper()
    else:
        entity_id = None 

    if choice == 'B':
        get_all_entities(session, EntityClass)
        return
    
    if choice in ('A', 'C', 'D'):
        if choice == 'A':
            if EntityClass == Klien:
                nama = input("Masukkan Nama Pelanggan: ")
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
        
        entity = session.query(EntityClass).filter_by(**{identifier_name: entity_id}).first()
        if not entity:
            print(f"Data ID {entity_id} tidak ditemukan.")
            return

        if choice == 'C':
            if EntityClass == Klien:
                new_name = input("Masukkan Nama Pelanggan baru: ")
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
        print("\n========================================================")
        print("APLIKASI DAL SWASTIKA EVENT ORGANIZER")
        print("========================================================")
        print("A. Pelanggan Baru & Booking Lengkap (Proses Bisnis)") 
        print("B. Kelola Data Master & UoW (Menu Teknis)") 
        print("C. Tampilkan Semua Data Booking Lengkap") 
        print("0. Keluar")
        
        main_choice = input("Pilih menu (A/B/C/0): ").upper()

        if main_choice == 'A':
            handle_new_customer(session, engine)
        
        elif main_choice == 'B':
            handle_master_menu(session)
        
        elif main_choice == 'C':
            display_all_bookings(session) 

        elif main_choice == '0':
            print("Keluar dari aplikasi. Sampai jumpa!")
            break
        else:
            print("Pilihan tidak valid. Silakan coba lagi.")

    session.close()

if __name__ == "__main__":
    print("Aplikasi DAL siap dijalankan.")
    start_application()