import json
import os
import pandas as pd
from flask import Flask, render_template, redirect, url_for, request, flash, send_from_directory
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from analysis.pipeline import (
    load_dataset,
    standardize_data,
    apply_unique_filter,
    clean_dataset,
    compute_statistics,
    generate_visualizations_and_exports,
)
from forms import RegisterForm, LoginForm, ProfileForm
from models import db, User, Student

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_PATH = os.path.abspath(
    os.path.join(BASE_DIR, "..", "data", "MiningProcess_Flotation_Plant_Database.csv")
)
OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")

app = Flask(__name__, instance_relative_config=True)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-prod")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(app.instance_path, "app.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png"}
app.config["UPLOAD_FOLDER"] = os.path.join(app.static_folder, "uploads")

csrf = CSRFProtect(app)
db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def allowed_file(filename, mimetype):
    has_ext = "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    has_mime = mimetype in ALLOWED_MIME_TYPES
    return has_ext and has_mime


def run_ind01_pipeline():
    raw = load_dataset(DATASET_PATH)
    std, std_summary = standardize_data(raw)
    flt = apply_unique_filter(std, start_date="2017-04-01", end_date="2017-04-30")
    cln, clean_summary = clean_dataset(flt)
    stats_out = compute_statistics(cln, ddof=1)
    outputs = generate_visualizations_and_exports(cln, stats_out, clean_summary, OUTPUTS_DIR)
    return {
        "std_summary": std_summary,
        "clean_summary": clean_summary,
        "stats": stats_out,
        "outputs": outputs,
        "preview_rows": cln[["date", "Ore Pulp Flow", "% Silica Concentrate", "% Iron Concentrate"]]
        .head(15)
        .to_dict(orient="records"),
    }


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/contact")
def contact():
    return render_template("contact.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        existing_user = User.query.filter_by(email=form.email.data).first()
        if existing_user:
            flash("Email already registered.")
            return redirect(url_for("register"))

        hashed_pw = generate_password_hash(form.password.data)
        user = User(email=form.email.data, password=hashed_pw, role=form.role.data)
        db.session.add(user)
        db.session.commit()
        flash("Registration successful!")
        return redirect(url_for("login"))
    return render_template("register.html", form=form)


@app.route("/login", methods=["GET", "POST"])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and check_password_hash(user.password, form.password.data):
            login_user(user)
            flash("Logged in successfully.")
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.")
    return render_template("login.html", form=form)


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return render_template("logout.html")


@app.route("/dashboard")
@login_required
def dashboard():
    results_file = os.path.join(OUTPUTS_DIR, "tables", "ind01_results.json")
    preview_file = os.path.join(OUTPUTS_DIR, "tables", "cleaned_preview.csv")
    if not os.path.exists(results_file):
        data = run_ind01_pipeline()
    else:
        with open(results_file, "r", encoding="utf-8") as f:
            saved = json.load(f)
        preview_df = pd.read_csv(preview_file) if os.path.exists(preview_file) else pd.DataFrame()
        data = {
            "clean_summary": saved.get("cleaning_summary", {}),
            "stats": saved.get("statistics", {}),
            "outputs": {
                "static_graphs": [
                    "silica_histogram.png",
                    "silica_period_boxplot.png",
                    "flow_vs_silica_scatter.png",
                ],
                "animations": [
                    "daily_silica_animation.html",
                    "rolling_silica_animation.html",
                ],
            },
            "preview_rows": preview_df[["date", "Ore Pulp Flow", "% Silica Concentrate", "% Iron Concentrate"]]
            .head(15)
            .to_dict(orient="records")
            if not preview_df.empty
            else [],
        }
    return render_template("dashboard.html", data=data)


@app.route("/run-analysis", methods=["POST"])
@login_required
def run_analysis():
    try:
        run_ind01_pipeline()
        flash("IND-01 analysis and visualizations refreshed successfully.")
    except Exception as exc:
        flash(f"Pipeline error: {exc}")
    return redirect(url_for("dashboard"))


@app.route("/research-outputs/static/<path:filename>")
@login_required
def serve_static_output(filename):
    return send_from_directory(os.path.join(OUTPUTS_DIR, "static"), filename)


@app.route("/research-outputs/animations/<path:filename>")
@login_required
def serve_animation_output(filename):
    return send_from_directory(os.path.join(OUTPUTS_DIR, "animations"), filename)


@app.route("/students")
@login_required
def students():
    student_list = Student.query.order_by(Student.full_name).all()
    return render_template("students.html", students=student_list)


@app.route("/add-student", methods=["POST"])
@login_required
def add_student():
    if current_user.role != "admin":
        flash("Permission denied: Only admin users can add students.")
        return redirect(url_for("students"))

    name = request.form["name"]
    email = request.form["email"]
    student = Student(full_name=name, email=email)
    db.session.add(student)
    db.session.commit()
    return redirect(url_for("students"))


@app.route("/delete-student/<int:id>")
@login_required
def delete_student(id):
    if current_user.role != "admin":
        flash("Permission denied: Only admin users can delete students.")
        return redirect(url_for("students"))

    student = Student.query.get_or_404(id)
    db.session.delete(student)
    db.session.commit()
    return redirect(url_for("students"))


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    form = ProfileForm()
    if form.validate_on_submit():
        user = User.query.get_or_404(current_user.id)
        if form.display_name.data:
            user.display_name = form.display_name.data.strip()

        file = form.picture.data
        if file and file.filename:
            if not allowed_file(file.filename, file.mimetype):
                flash("Invalid file format. Only JPG, JPEG, and PNG images are allowed.")
                return redirect(url_for("profile"))

            os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
            safe_name = secure_filename(file.filename)
            stored_name = f"user_{user.id}_{safe_name}"
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], stored_name))
            user.image_filename = stored_name

        db.session.commit()
        flash("Profile updated successfully!")
        return redirect(url_for("profile"))
    elif request.method == "GET":
        form.display_name.data = current_user.display_name

    return render_template("profile.html", form=form)


@app.errorhandler(404)
def page_not_found(e):
    return render_template("404.html"), 404


if __name__ == "__main__":
    if not os.path.exists(os.path.join(app.instance_path, "app.db")):
        os.makedirs(app.instance_path, exist_ok=True)
    with app.app_context():
        db.create_all()
    app.run(debug=True)