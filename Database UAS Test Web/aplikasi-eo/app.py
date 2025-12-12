from flask import Flask, render_template, request, redirect, url_for, session, make_response, json
from datetime import date, datetime
from decimal import Decimal
from functools import wraps 
from uow_logic import (
    engine, Session, UnitOfWork, 
    generate_new_klien_id, generate_id, 
    calculate_total_price, Klien, Event, Package, Vendor, Staf, text,
    seed_all_data, _create_entity, _delete_entity, serialize_sqlalchemy_objects,
    execute_advanced_logic
) 

app = Flask(__name__)
app.secret_key = 'super_secret_key_eo_swastika' 

MODEL_MAP = {'klien': Klien, 'vendor': Vendor, 'staf': Staf, 'package': Package, 'event': Event}

# --- DECORATOR OTORISASI ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def role_required(role):
    def wrapper(fn):
        @wraps(fn)
        def decorated_view(*args, **kwargs):
            if session.get('role') != role:
                return redirect(url_for('unauthorized'))
            return fn(*args, **kwargs)
        return decorated_view
    return wrapper

# --- ENDPOINTS OTENTIKASI & UTAMA ---

@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/unauthorized')
def unauthorized():
    return render_template('unauthorized.html') 

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        if username == 'admin' and password == 'admin123':
            session['logged_in'] = True
            session['role'] = 'admin'
            return redirect(url_for('admin_dashboard'))
        elif username == 'user' and password == 'user123':
            session['logged_in'] = True
            session['role'] = 'user'
            return redirect(url_for('register_customer'))
        else:
            return render_template('login.html', error="Username atau Password salah.")
    return render_template('login.html', error=None)

@app.route('/logout')
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/seed')
@role_required('admin')
def seed_data():
    db_session = Session()
    try:
        seed_all_data(db_session) 
        db_session.close()
        return redirect(url_for('admin_dashboard', status_msg="✅ Data Master dan Booking Awal berhasil di-seed!"))
    except Exception as e:
        db_session.close()
        return redirect(url_for('admin_dashboard', status_msg=f"❌ GAGAL SEED: {e}"))

# --- PROSES BISNIS (USER / MENU A) ---
@app.route('/register', methods=['GET', 'POST'])
@login_required
@role_required('user')
def register_customer():
    db_session = Session()
    events = db_session.query(Event).all()
    packages = db_session.query(Package).all()
    vendors = db_session.query(Vendor).all()
    
    if request.method == 'POST':
        try:
            klien_nama = request.form['klien_nama']
            event_date_str = request.form['event_date']
            event_date = date.fromisoformat(event_date_str)
            event_id = request.form['event_id']
            package_id = request.form['package_id']
            vendor_ids_only = request.form.getlist('vendors')
            payment_choice = request.form['payment_choice']

            if not vendor_ids_only:
                raise ValueError("Minimal harus memilih satu vendor.")
            
            # 1. Ambil semua PIC Vendor yang dipilih
            vendor_pic_results = db_session.execute(
                text("SELECT v.staf_id, s.staf_nama FROM vendor v JOIN staf s ON v.staf_id = s.staf_id WHERE vendor_id IN :v_ids"), 
                {"v_ids": tuple(vendor_ids_only)}
            ).fetchall()
            
            # 2. Ambil SEMUA Staf unik yang terlibat (Koordinator Projek)
            unique_staf_ids = set([row.staf_id for row in vendor_pic_results])
            
            # 3. Kumpulkan SEMUA NAMA Staf unik untuk tampilan sukses
            all_staf_names = db_session.execute(
                text("SELECT GROUP_CONCAT(staf_nama SEPARATOR ', ') AS names FROM staf WHERE staf_id IN :s_ids"),
                {"s_ids": tuple(unique_staf_ids)}
            ).scalar()
            
            total_price = calculate_total_price(db_session, package_id, vendor_ids_only)
            status = 'FULLY PAID' if payment_choice == 'C' else ('PARTIALLY PAID' if payment_choice == 'B' else 'UNPAID')

            klien_id_new = generate_new_klien_id(db_session)
            booking_id_new = generate_id(db_session, 'B')
            
            # UoW COMMIT
            with UnitOfWork(engine) as conn:
                conn.execute(text("INSERT INTO klien (klien_id, nama_klien) VALUES (:k_id, :k_nama)"), {"k_id": klien_id_new, "k_nama": klien_nama})
                conn.execute(text("INSERT INTO booking (booking_id, klien_id, event_id, package_id, tanggal_booking, status, total_biaya) VALUES (:b_id, :k_id, :e_id, :p_id, :tgl, :status, :price)"),
                             {"b_id": booking_id_new, "k_id": klien_id_new, "e_id": event_id, "p_id": package_id, "tgl": event_date, "price": total_price, "status": status})
                
                # INSERT SEMUA PIC VENDOR ke booking_staf
                unique_staf_list = [{'b_id': booking_id_new, 's_id': s_id} for s_id in unique_staf_ids]
                conn.execute(text("INSERT INTO booking_staf (booking_id, staf_id) VALUES (:b_id, :s_id)"), unique_staf_list) 
                
                all_vendor_rel = [{'b_id': booking_id_new, 'v_id': vd} for vd in vendor_ids_only]
                conn.execute(text("INSERT INTO booking_vendor (booking_id, vendor_id) VALUES (:b_id, :v_id)"), all_vendor_rel)
            
            # Hitung sisa tagihan
            if status == 'PARTIALLY PAID':
                remaining_cost = total_price / 2
            elif status == 'FULLY PAID':
                remaining_cost = Decimal(0)
            else:
                remaining_cost = total_price

            db_session.close()
            return redirect(url_for('success_page', 
                                    booking_id=booking_id_new, 
                                    status=status,
                                    total_price=str(total_price),
                                    remaining_cost=str(remaining_cost),
                                    staf_handlers=all_staf_names)) # Kirim SEMUA NAMA STAF

        except Exception as e:
            db_session.close()
            return render_template('register.html', error=f"Transaksi GAGAL: {e}", events=events, packages=packages, vendors=vendors)
            
    db_session.close()
    return render_template('register.html', events=events, packages=packages, vendors=vendors)

# --- MENU ADMIN: DASHBOARD & BOOKING MANAGEMENT ---

@app.route('/admin')
@role_required('admin')
def admin_dashboard():
    db_session = Session()
    query = text("""
        SELECT b.booking_id, k.nama_klien, b.tanggal_booking, b.status, b.total_biaya 
        FROM booking b JOIN klien k ON b.klien_id = k.klien_id 
        ORDER BY b.tanggal_booking DESC
    """)
    bookings = db_session.execute(query).fetchall()
    db_session.close()
    status_msg = request.args.get('status_msg')
    return render_template('admin_dashboard.html', bookings=bookings, status_msg=status_msg, role=session.get('role'))


@app.route('/admin/booking', methods=['GET', 'POST'])
@role_required('admin')
def admin_booking_management():
    db_session = Session()
    
    # Query untuk Booking Management (Menambahkan Nama SEMUA Staf Handler)
    query = text("""
        SELECT 
            b.booking_id, 
            k.nama_klien, 
            b.tanggal_booking, 
            b.status, 
            b.total_biaya,
            GROUP_CONCAT(s.staf_nama SEPARATOR ', ') AS staf_handlers
        FROM booking b 
        JOIN klien k ON b.klien_id = k.klien_id 
        JOIN booking_staf bs ON b.booking_id = bs.booking_id
        JOIN staf s ON bs.staf_id = s.staf_id
        GROUP BY b.booking_id
        ORDER BY b.tanggal_booking DESC
    """)
    
    status_msg = None
    
    if request.method == 'POST':
        action = request.form.get('action')
        booking_id = request.form.get('booking_id')
        
        try:
            if action == 'delete':
                with UnitOfWork(engine) as conn:
                    conn.execute(text("DELETE FROM booking_staf WHERE booking_id = :id"), {"id": booking_id})
                    conn.execute(text("DELETE FROM booking_vendor WHERE booking_id = :id"), {"id": booking_id})
                    conn.execute(text("DELETE FROM booking WHERE booking_id = :id"), {"id": booking_id})
                status_msg = f"❌ Booking ID {booking_id} berhasil dihapus."
            
            elif action == 'update_status':
                new_status = request.form.get('new_status')
                with UnitOfWork(engine) as conn:
                    conn.execute(text("UPDATE booking SET status = :status WHERE booking_id = :id"), 
                                 {"status": new_status, "id": booking_id})
                status_msg = f"✨ Status Booking ID {booking_id} berhasil diupdate menjadi {new_status}."
                
        except Exception as e:
            status_msg = f"❌ Operasi GAGAL: {e}"

    bookings = db_session.execute(query).fetchall()
    db_session.close()
    return render_template('admin_booking_crud.html', bookings=bookings, status_msg=status_msg)


@app.route('/admin/master/<string:table_name>', methods=['GET', 'POST'])
@role_required('admin')
def admin_crud_master(table_name):
    # ... (Logika CRUD Master sama) ...
    Model = MODEL_MAP.get(table_name.lower())
    if not Model:
        return redirect(url_for('admin_dashboard', status_msg="Tabel tidak ditemukan!"))
    
    db_session = Session()
    pk_name = Model.__table__.primary_key.columns.keys()[0]
    headers = [c.name.capitalize() for c in Model.__table__.columns]
    
    if request.method == 'POST':
        action = request.form.get('action')
        entity_id = request.form.get('entity_id')
        
        try:
            if action == 'delete':
                entity = db_session.get(Model, entity_id)
                if entity:
                    _delete_entity(db_session, entity, entity_id)
                    return redirect(url_for('admin_crud_master', table_name=table_name, status_msg=f"❌ Data {entity_id} berhasil dihapus."))
                
                raise ValueError(f"ID {entity_id} tidak ditemukan.")
            
            elif action == 'create' or action == 'update':
                new_data = {}
                for col in Model.__table__.columns:
                    form_value = request.form.get(col.name)
                    if form_value and form_value != '': 
                        new_data[col.name] = form_value
                
                if action == 'create':
                    if table_name == 'klien':
                         new_data['klien_id'] = generate_new_klien_id(db_session)
                         
                    _create_entity(db_session, Model(**new_data))
                    status_msg = f"✅ Data baru berhasil dibuat: {new_data.get('klien_id') or new_data.get(pk_name)}"
                
                elif action == 'update':
                    entity = db_session.get(Model, entity_id)
                    if not entity: raise ValueError("Data tidak ditemukan untuk diupdate.")
                        
                    for key, value in new_data.items():
                         if key != pk_name: 
                            setattr(entity, key, value) 
                    db_session.commit()
                    status_msg = f"✨ Data {entity_id} berhasil diupdate."
                    
                return redirect(url_for('admin_crud_master', table_name=table_name, status_msg=status_msg))

        except Exception as e:
             db_session.rollback()
             db_session.close()
             data_raw = db_session.query(Model).all()
             return render_template('admin_crud_view.html', table_name=table_name.capitalize(), error=f"Operasi GAGAL: {e}", data=data_raw, pk_name=pk_name)
    
    status_msg = request.args.get('status_msg')
    data_raw = db_session.query(Model).all()
    data_json_safe = serialize_sqlalchemy_objects(data_raw) 
    headers = [c.name.capitalize() for c in Model.__table__.columns]

    db_session.close()
    return render_template('admin_crud_view.html', 
                           table_name=table_name.capitalize(), 
                           data=data_raw, 
                           data_json_safe=data_json_safe, 
                           headers=headers, 
                           status_msg=status_msg, 
                           pk_name=pk_name)


# --- MENU ADMIN: LOGIKA TEKNIS (Dihapus) ---
@app.route('/admin/teknis')
@role_required('admin')
def admin_teknis():
    return redirect(url_for('admin_dashboard')) 

@app.route('/success')
@login_required
def success_page():
    booking_id = request.args.get('booking_id')
    status = request.args.get('status')
    total_price = request.args.get('total_price') 
    remaining_cost = request.args.get('remaining_cost')
    staf_handlers = request.args.get('staf_handlers') # AMBIL SEMUA NAMA STAF
    
    try:
        total_price_fmt = "Rp{:,}".format(Decimal(total_price).quantize(Decimal('1')))
        remaining_cost_fmt = "Rp{:,}".format(Decimal(remaining_cost).quantize(Decimal('1')))
    except:
        total_price_fmt = "N/A"
        remaining_cost_fmt = "N/A"
    
    return render_template('success.html', 
                           booking_id=booking_id, 
                           status=status,
                           total_price=total_price_fmt,
                           remaining_cost=remaining_cost_fmt,
                           staf_handlers=staf_handlers) # Kirim ke template

# --- START SERVER ---
if __name__ == '__main__':
    app.run(debug=True, use_reloader=False)