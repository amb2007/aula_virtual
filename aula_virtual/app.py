import os
from flask import Flask, render_template, request, redirect, url_for, jsonify, session, flash, send_from_directory
from flask_mysqldb import MySQL
import MySQLdb.cursors
from werkzeug.utils import secure_filename

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__)
app.secret_key = "clave_super_secreta"
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Config MySQL
app.config['MYSQL_HOST'] = 'localhost'
app.config['MYSQL_USER'] = 'root'
app.config['MYSQL_PASSWORD'] = 'Agustin-2007'
app.config['MYSQL_DB'] = 'classroom'
conexion = MySQL(app)
# ------------------- LOGIN -------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        cursor = conexion.connection.cursor(MySQLdb.cursors.DictCursor)
        cursor.execute("SELECT * FROM usuarios WHERE email=%s AND contraseña=%s", (email, password))
        user = cursor.fetchone()

        if user:
            session["id"] = user["id"]
            session["usuario"] = user["email"]
            session["rol"] = user["rol"]

            if user["rol"] == "admin":
                return redirect(url_for("admin"))
            elif user["rol"] == "profesor":
                return redirect(url_for("profesor"))
            elif user["rol"] == "alumno":
                return redirect(url_for("alumno"))
            else:
                return redirect(url_for("index"))
        else:
            flash("Email o contraseña incorrectos", "danger")
            return redirect(url_for("login"))

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

# ------------------- ADMIN -------------------
@app.route("/admin", methods=["GET", "POST"])
def admin():
    if "usuario" not in session or session.get("rol") != "admin":
        return redirect(url_for("login"))

    if request.method == "POST":
        nombre = request.form["nombre"]
        apellido = request.form["apellido"]
        email = request.form["email"]
        password = request.form["password"]
        rol = request.form["rol"]

        cursor = conexion.connection.cursor()
        sql = "INSERT INTO usuarios (nombre, apellido, email, contraseña, rol) VALUES (%s,%s,%s,%s,%s)"
        cursor.execute(sql, (nombre, apellido, email, password, rol))
        conexion.connection.commit()

    return render_template("admin.html")

# ------------------- PROFESOR -------------------
@app.route("/profesor", methods=["GET", "POST"])
def profesor():
    if "usuario" not in session or session.get("rol") != "profesor":
        return redirect(url_for("login"))

    cursor = conexion.connection.cursor()

    if request.method == "POST":
        nombre = request.form["nombre"]
        descripcion = request.form["descripcion"]
        codigo = request.form["codigo"]
        profesor_id = session["id"]
        alumnos_ids = request.form.getlist("alumnos")

        cursor.execute("INSERT INTO clases (nombre, descripcion, codigo_clase, profesor_id) VALUES (%s,%s,%s,%s)",
                       (nombre, descripcion, codigo, profesor_id))
        conexion.connection.commit()

        clase_id = cursor.lastrowid
        for alumno_id in alumnos_ids:
            cursor.execute("INSERT INTO clase_alumnos (clase_id, alumno_id) VALUES (%s, %s)", (clase_id, alumno_id))
        conexion.connection.commit()

    cursor.execute("SELECT * FROM clases WHERE profesor_id=%s", (session["id"],))
    clases = cursor.fetchall()

    cursor.execute("SELECT id, nombre, apellido FROM usuarios WHERE rol='alumno'")
    alumnos = cursor.fetchall()

    return render_template("profesor.html", clases=clases, alumnos=alumnos)

@app.route("/alumno")
@app.route("/alumno")
def alumno():
    if "usuario" not in session or session.get("rol") != "alumno":
        return redirect(url_for("login"))

    cursor = conexion.connection.cursor()
    sql = """SELECT c.id, c.nombre, u.nombre, u.apellido
             FROM clases c
             JOIN clase_alumnos ca ON c.id = ca.clase_id
             JOIN usuarios u ON c.profesor_id = u.id
             WHERE ca.alumno_id = %s"""
    cursor.execute(sql, (session["id"],))
    clases = cursor.fetchall()

    return render_template("alumno.html", clases=clases)


@app.route('/')
def index():
    saludo = f"Bienvenido {session['usuario']} (Rol: {session['rol']})" if "usuario" in session else "Bienvenido"
    data = {
        "titulo": "index",
    }
    return render_template('login.html', data=data)

def pagina_no_encontrada(error):
    return redirect(url_for('index'))



@app.route("/clase/<int:clase_id>")
@app.route("/clase/<int:clase_id>")
def clase_detalle(clase_id):
    if "usuario" not in session:
        return redirect(url_for("login"))

    cursor = conexion.connection.cursor(MySQLdb.cursors.DictCursor)

    # Verificar acceso según rol
    if session["rol"] == "profesor":
        cursor.execute("SELECT * FROM clases WHERE id=%s AND profesor_id=%s", (clase_id, session["id"]))
        clase = cursor.fetchone()
    elif session["rol"] == "alumno":
        cursor.execute("""SELECT c.* FROM clases c
                          JOIN clase_alumnos ca ON c.id=ca.clase_id
                          WHERE c.id=%s AND ca.alumno_id=%s""",
                       (clase_id, session["id"]))
        clase = cursor.fetchone()
    else:
        return redirect(url_for("index"))

    if not clase:
        flash("No tienes permiso para acceder a esta clase", "danger")
        return redirect(url_for("index"))

    # Materiales de la clase
    cursor.execute("SELECT * FROM materiales WHERE clase_id=%s", (clase_id,))
    materiales = cursor.fetchall()

    # Comentarios con nombre de usuario
    cursor.execute("""SELECT u.nombre, u.apellido, c.mensaje, c.fecha
                      FROM comentarios c
                      JOIN usuarios u ON c.usuario_id=u.id
                      WHERE c.clase_id=%s ORDER BY c.fecha DESC""", (clase_id,))
    comentarios = cursor.fetchall()

    return render_template("clase.html", clase=clase, materiales=materiales, comentarios=comentarios)

@app.route("/clase/<int:clase_id>/subir", methods=["POST"])
def subir_material(clase_id):
    if "usuario" not in session or session["rol"] != "profesor":
        return redirect(url_for("login"))

    titulo = request.form["titulo"]
    descripcion = request.form["descripcion"]
    archivo = request.files["archivo"]

    if archivo:
        filename = secure_filename(archivo.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        archivo.save(filepath)

        cursor = conexion.connection.cursor()
        sql = """INSERT INTO materiales (clase_id, titulo, descripcion, tipo, url)
                 VALUES (%s, %s, %s, %s, %s)"""
        tipo = filename.split(".")[-1]
        cursor.execute(sql, (clase_id, titulo, descripcion, tipo, url_for('descargar', filename=filename)))
        conexion.connection.commit()

    return redirect(url_for("clase_detalle", clase_id=clase_id))

@app.route("/uploads/<filename>")
def descargar(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route("/clase/<int:clase_id>/comentar", methods=["POST"])
@app.route("/clase/<int:clase_id>/comentar", methods=["POST"])
def comentar(clase_id):
    if "usuario" not in session:
        return redirect(url_for("login"))

    mensaje = request.form["mensaje"]
    usuario_id = session["id"]

    cursor = conexion.connection.cursor()
    sql = "INSERT INTO comentarios (clase_id, usuario_id, mensaje) VALUES (%s, %s, %s)"
    cursor.execute(sql, (clase_id, usuario_id, mensaje))
    conexion.connection.commit()

    return redirect(url_for("clase_detalle", clase_id=clase_id))



if __name__ == '__main__':
    context = ('certs/cert.pem', 'certs/key.pem')
    app.run(host='0.0.0.0', port=5000, ssl_context=context, debug=True)
    app.register_error_handler(404, pagina_no_encontrada)
    app.run(debug=True, port=5000)
