import os
from sqlalchemy import create_engine, Column, String, text 
from sqlalchemy.orm import sessionmaker, declarative_base
from datetime import date 
import random
import string
from decimal import Decimal

# ==============================================================================
# 0. KONFIGURASI DATABASE & UoW CLASS
# ==============================================================================
DATABASE_URI = "mysql+pymysql://root:@127.0.0.1/event_organizer?charset=utf8mb4"

try:
    engine = create_engine(DATABASE_URI, echo=False)
except Exception as e:
    print(f"ERROR: Gagal membuat engine koneksi: {e}")
    pass 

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
            try: self.tx.rollback()
            except Exception as rollback_error: print(f"ERROR saat Rollback: {rollback_error}")
            finally: self.conn.close()
            return False 
        else:
            try:
                self.tx.commit()
                print("✅ UoW: Transaksi berhasil. Melakukan COMMIT.")
            except Exception as commit_error:
                self.tx.rollback()
                print(f"🚨 UoW: Gagal COMMIT. Melakukan ROLLBACK. Error: {commit_error}")
            finally: self.conn.close()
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
    pass

# ==============================================================================
# 2. FUNGSI UTILITY & CRUD DASAR
# ==============================================================================

def serialize_sqlalchemy_objects(data_list):
    """Mengubah daftar objek SQLAlchemy menjadi daftar dictionary standar (JSON-safe)."""
    result = []
    for item in data_list:
        serialized = {}
        for key, value in item.__dict__.items():
            if not key.startswith('_'): 
                if isinstance(value, Decimal):
                    serialized[key] = str(value)
                elif isinstance(value, bytes):
                     serialized[key] = value.decode('utf-8')
                else:
                    serialized[key] = value
        result.append(serialized)
    return result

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

def _create_entity(session, entity):
    try:
        session.add(entity)
        session.commit()
    except Exception as e:
        session.rollback()
        raise e 

def cleanup_klien_relations(session, klien_id):
    booking_ids_to_delete = session.execute(
        text("SELECT booking_id FROM booking WHERE klien_id = :k_id"), {"k_id": klien_id}
    ).fetchall()
    
    if not booking_ids_to_delete: return 

    for (b_id,) in booking_ids_to_delete:
        session.execute(text("DELETE FROM booking_vendor WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking_staf WHERE booking_id = :b_id"), {"b_id": b_id})
        session.execute(text("DELETE FROM booking WHERE booking_id = :b_id"), {"b_id": b_id})
        
    session.commit()

def _delete_entity(session, entity, entity_id):
    if entity:
        if isinstance(entity, Klien):
            cleanup_klien_relations(session, entity_id)

        try:
            session.delete(entity)
            session.commit()
        except Exception as e:
            session.rollback()
            raise e
    
def seed_all_data(session):
    print("\n[START] Menambahkan data awal...")

    klien_data = [("K001", "Andi Wijaya"), ("K002", "Sari Lestari"), ("K003", "Putu Adi"), ("K007", "Kadek Aria")]
    package_data = [("P001", "Diamond"), ("P002", "Gold"), ("P003", "Silver"), ("P004", "Bronze")]
    event_data = [("E001", "Pernikahan"), ("E002", "Seminar"), ("E005", "Gathering")]
    staf_data = [("S001", "Budi"), ("S002", "Sinta"), ("S003", "Rina"), ("S009", "Danvi"), ("S006", "Made"), ("S007", "Ratih")]
    vendor_data = [
        ("V011", "Catering A", "Catering", "15000000", "S001"), 
        ("V012", "Catering B", "Catering", "20000000", "S006"), 
        ("V031", "Sound A", "Sound System", "5000000", "S003"),
        ("V021", "Dekorasi A", "Dekorasi", "10000000", "S002"),
    ]
    
    # 1. Insert Data Master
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
    
    # 2. Insert Data Booking (Contoh data yang dibooking pada 2026-01-01)
    try:
        booking_data = [
            ('B090', 'K002', 'E001', 'P001', date(2026, 1, 1), 'PARTIALLY PAID', 90000000), 
        ]
        session.execute(text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, total_biaya) VALUES (:b_id, :k_id, :e_id, :p_id, :tgl, :status, :price)"),
                        [{"b_id": bid, "k_id": kid, "e_id": eid, "p_id": pid, "tgl": tgl, "status": stat, "price": price} for bid, kid, eid, pid, tgl, stat, price in booking_data])
        
        session.execute(text("INSERT INTO booking_vendor (booking_id, vendor_id) VALUES ('B090', 'V012')"))
        session.execute(text("INSERT INTO booking_staf (booking_id, staf_id) VALUES ('B090', 'S006')"))
        session.commit()
    except Exception as e:
        session.rollback()
    print("[END] Seeding Data Selesai.")

def execute_advanced_logic(session, test_type):
    """Menguji fungsionalitas database tingkat lanjut dan mengembalikan hasil sebagai string."""
    
    output = []

    if test_type == 'UOW_CREATE':
        try:
            with UnitOfWork(engine) as conn:
                new_booking_id = 'B' + ''.join(random.choices(string.digits, k=3))
                conn.execute(text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, total_biaya) VALUES (:b_id, 'K001', 'E001', 'P001', CURDATE(), 'TEST_UOW', 1000000)"), {"b_id": new_booking_id})
                conn.execute(text("INSERT INTO booking_staf (booking_id, staf_id) VALUES (:b_id, 'S001')"), {"b_id": new_booking_id})
                output.append(f"✅ Uji UoW CREATE Selesai.")
                output.append(f"   - Hasil: Data Booking {new_booking_id} berhasil di-COMMIT.")
        except Exception as e:
            session.rollback()
            output.append(f"❌ GAGAL UoW CREATE! Database di-ROLLBACK.")
            output.append(f"   - Detail Error: {e}")
        
    elif test_type == 'ADVANCED':
        try:
            # Uji View/Select Kompleks
            result_view = session.execute(text("""
                SELECT k.nama_klien, b.total_biaya FROM booking b
                JOIN klien k ON b.klien_id = k.klien_id
                ORDER BY b.total_biaya DESC LIMIT 1
            """)).fetchone()
            
            output.append("✨ Uji Advanced Objects Berhasil Dijalankan:")
            output.append(f"   - Klien dengan Biaya Terbesar: {result_view.nama_klien} (Rp{result_view.total_biaya:,})")
            output.append("   - Status Trigger: Jika Anda mengubah data, log audit akan dibuat di database (Cek Konsol).")

        except Exception as e:
            output.append(f"❌ GAGAL Uji Advanced Objects (Pastikan View/Function ada di DB): {e}")
            
    return "\n".join(output)