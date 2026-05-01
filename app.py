import streamlit as st
from streamlit_gsheets import GSheetsConnection
import pandas as pd
from datetime import datetime
import hashlib

# --- CONFIGURACIÓN DE PÁGINA ---
st.set_page_config(page_title="Gota de Leche - Gestión Online", layout="wide")

# --- CONEXIÓN A GOOGLE SHEETS ---
# Configura la conexión (debes tener el archivo .streamlit/secrets.toml con el link de tu hoja)
conn = st.connection("gsheets", type=GSheetsConnection)

# --- SEGURIDAD ---
def generar_hash(password):
    return hashlib.sha256(str.encode(password)).hexdigest()

def cargar_datos_completos():
    try:
        # Cargamos cada pestaña de tu Google Sheets
        stock = conn.read(worksheet="Stock", ttl=0)
        entregas = conn.read(worksheet="Entregas", ttl=0)
        donaciones = conn.read(worksheet="Donaciones", ttl=0)
        usuarios = conn.read(worksheet="Usuarios", ttl=0)
        return stock, entregas, donaciones, usuarios
    except Exception as e:
        st.error(f"Error al conectar con Google Sheets: {e}")
        return None, None, None, None

# --- INICIO DE SESIÓN ---
if 'autenticado' not in st.session_state:
    st.session_state.autenticado = False

# Carga inicial de datos
stock_df, entregas_df, donaciones_df, usuarios_df = cargar_datos_completos()

if not st.session_state.autenticado:
    st.title("🔐 Acceso Gota de Leche - Online")
    with st.form("login_form"):
        u = st.text_input("Usuario")
        p = st.text_input("Contraseña", type="password")
        if st.form_submit_button("Entrar"):
            hash_p = generar_hash(p)
            user_match = usuarios_df[(usuarios_df['Usuario'] == u) & (usuarios_df['Clave'] == hash_p)]
            if not user_match.empty:
                st.session_state.autenticado = True
                st.session_state.usuario_actual = u
                st.session_state.rol_actual = user_match.iloc[0]['Rol']
                st.rerun()
            else:
                st.error("Credenciales incorrectas")
else:
    # --- PANEL PRINCIPAL ---
    st.sidebar.title(f"👤 {st.session_state.usuario_actual}")
    menu = ["📝 Registrar Entrega", "➕ Cargar Donación", "📊 Resumen de Stock", "📜 Historial"]
    if st.session_state.rol_actual == "Administrador":
        menu.append("⚙️ Gestión Usuarios")
    
    choice = st.sidebar.radio("Navegación", menu)
    if st.sidebar.button("Cerrar Sesión"):
        st.session_state.autenticado = False
        st.rerun()

    # --- FUNCIONALIDADES ---

    if choice == "📝 Registrar Entrega":
        st.header("📝 Registro de Entrega")
        with st.form("f_ent"):
            c1, c2, c3 = st.columns(3)
            ficha = c1.text_input("N° Ficha")
            talla = c2.selectbox("Talla", ["M", "G", "XG", "XXG", "No aplica"])
            cant = c3.number_input("Cantidad", min_value=0, step=1)
            lch = st.checkbox("Leche")
            nst = st.checkbox("Nestúm")
            obs = st.text_area("Observaciones")
            
            if st.form_submit_button("Guardar"):
                # 1. Crear nueva fila
                nueva_fila = pd.DataFrame([{
                    "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "N_Ficha": ficha, "Talla_Pañal": talla, "Cant_Pañales": cant,
                    "Leche": "Sí" if lch else "No", "Nestum": "Sí" if nst else "No",
                    "Observaciones": obs, "Usuario": st.session_state.usuario_actual
                }])
                
                # 2. Actualizar DataFrame de entregas
                actual_entregas = pd.concat([entregas_df, nueva_fila], ignore_index=True)
                
                # 3. Actualizar Stock en el DataFrame
                actual_stock = stock_df.copy()
                if talla != "No aplica" and cant > 0:
                    idx = actual_stock.index[actual_stock["Producto"] == f"Pañal {talla}"][0]
                    actual_stock.at[idx, "Entregados"] += cant
                if lch:
                    actual_stock.at[actual_stock.index[actual_stock["Producto"] == "Leche"][0], "Entregados"] += 1
                if nst:
                    actual_stock.at[actual_stock.index[actual_stock["Producto"] == "Nestúm"][0], "Entregados"] += 1
                
                # 4. SUBIR A GOOGLE SHEETS
                conn.update(worksheet="Entregas", data=actual_entregas)
                conn.update(worksheet="Stock", data=actual_stock)
                st.success("Sincronizado con Google Drive correctamente.")

    elif choice == "➕ Cargar Donación":
        st.header("➕ Ingreso de Donación")
        with st.form("f_don"):
            prod = st.selectbox("Producto", stock_df["Producto"])
            cant_d = st.number_input("Cantidad", min_value=1, step=1)
            if st.form_submit_button("Sumar al Stock"):
                nueva_don = pd.DataFrame([{
                    "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "Producto": prod, "Cantidad": cant_d, "Usuario": st.session_state.usuario_actual
                }])
                actual_don = pd.concat([donaciones_df, nueva_don], ignore_index=True)
                
                actual_stock = stock_df.copy()
                idx_s = actual_stock.index[actual_stock["Producto"] == prod][0]
                actual_stock.at[idx_s, "Recibidos"] += cant_d
                
                conn.update(worksheet="Donaciones", data=actual_don)
                conn.update(worksheet="Stock", data=actual_stock)
                st.success("Stock actualizado en la nube.")

    elif choice == "📊 Resumen de Stock":
        st.header("📊 Stock en Tiempo Real")
        df_res = stock_df.copy()
        df_res["Saldo"] = df_res["Recibidos"] - df_res["Entregados"]
        df_res.index = df_res.index + 1

        def style_bajo(row):
            return ['background-color: #ff4b4b; color: white' if row.Saldo < 5 else '' for _ in row]

        st.dataframe(df_res.style.apply(style_bajo, axis=1), use_container_width=True)

    elif choice == "📜 Historial":
        st.subheader("Entregas")
        ent_v = entregas_df.copy()
        ent_v.index = ent_v.index + 1
        st.dataframe(ent_v, use_container_width=True)

    elif choice == "⚙️ Gestión Usuarios":
        st.header("Usuarios")
        with st.expander("Nuevo Usuario"):
            nu = st.text_input("Nombre")
            np = st.text_input("Clave", type="password")
            if st.button("Crear"):
                nuevo_u = pd.DataFrame([{"Usuario": nu, "Clave": generar_hash(np), "Rol": "Voluntario"}])
                actual_usuarios = pd.concat([usuarios_df, nuevo_u], ignore_index=True)
                conn.update(worksheet="Usuarios", data=actual_usuarios)
                st.success("Usuario guardado en la nube.")