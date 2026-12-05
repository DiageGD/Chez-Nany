import os
import httpx
from fastapi import FastAPI, HTTPException, status, Security, BackgroundTasks
from fastapi.security import APIKeyHeader
from fastapi.middleware.cors import CORSMiddleware
from database import supabase, ADMIN_API_KEY
from schemas import ReservationCreate, REOPENING_DATE, TableCreate, ClientAuth

app = FastAPI(
    title="API Chez Nany",
    description="Backend de gestion des réservations pour le restaurant Chez Nany",
    version="2.1.0"
)

BREVO_API_KEY = os.getenv("BREVO_API_KEY")
SENDER_EMAIL = "dasilvatiago77310@gmail.com"
SENDER_NAME = "Restaurant Chez Nany"

api_key_header = APIKeyHeader(name="X-Admin-Key", auto_error=False)

def verify_admin_key(api_key: str = Security(api_key_header)):
    if not api_key or api_key != ADMIN_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Accès non autorisé : clé Admin invalide ou manquante."
        )
    return api_key

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def send_confirmation_email(reservation: dict):
    if not BREVO_API_KEY:
        print("⚠️ BREVO_API_KEY manquante : e-mail de confirmation non envoyé.")
        return

    date_fr = "/".join(reversed(reservation["reservation_date"].split("-")))
    time_fr = reservation["reservation_time"][:5].replace(":", "h")
    emplacement = "Terrasse" if reservation["is_terrace"] else "Salle intérieure"
    notes_html = f"<p><strong>Votre note :</strong> {reservation['notes']}</p>" if reservation.get("notes") else ""

    html_content = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: auto; border: 1px solid #e0e0e0; border-radius: 8px; overflow: hidden;">
        <div style="background-color: #1a1a1a; color: #f39c12; padding: 20px; text-align: center;">
            <h1 style="margin: 0;">Chez Nany</h1>
            <p style="margin: 5px 0 0; color: #ffffff;">Confirmation de votre réservation</p>
        </div>
        <div style="padding: 25px; color: #333333; line-height: 1.6;">
            <p>Bonjour <strong>{reservation['client_firstname']} {reservation['client_lastname']}</strong>,</p>
            <p>Nous vous remercions d'avoir choisi <strong>Chez Nany</strong> pour votre prochain moment gourmand !</p>
            <p>Nous avons le plaisir de vous confirmer la bonne réception de votre réservation.</p>

            <div style="background-color: #f9f9f9; padding: 15px; border-left: 4px solid #f39c12; margin: 20px 0;">
                <p style="margin: 5px 0;">📅 <strong>Date :</strong> {date_fr}</p>
                <p style="margin: 5px 0;">🕒 <strong>Heure :</strong> {time_fr}</p>
                <p style="margin: 5px 0;">👥 <strong>Nombre de personnes :</strong> {reservation['people_count']}</p>
                <p style="margin: 5px 0;">📍 <strong>Emplacement souhaité :</strong> {emplacement}</p>
                {notes_html}
            </div>

            <p>Toute notre équipe sera ravie de vous accueillir et de partager avec vous un agréable moment autour de notre cuisine traditionnelle et de nos spécialités.</p>

            <div style="background-color: #fdf6ec; padding: 15px; border-radius: 6px; margin: 20px 0;">
                <p style="margin: 0 0 10px 0;">📍 <strong>Chez Nany</strong><br>
                2 place Anatole France<br>
                91270 Vigneux-sur-Seine</p>
                <p style="margin: 0;">📞 <strong>01 69 00 30 99</strong></p>
            </div>

            <p>En cas d'empêchement ou de modification de votre réservation, merci de nous prévenir afin que nous puissions nous organiser au mieux.</p>
            <p>Au plaisir de vous recevoir très bientôt !</p>
            <p style="margin-top: 25px;"><strong>L'équipe Chez Nany</strong><br>
            <em>La convivialité a toujours une place à table !</em></p>
        </div>
    </div>
    """

    payload = {
        "sender": {"name": SENDER_NAME, "email": SENDER_EMAIL},
        "replyTo": {"email": "chez-nany@orange.fr", "name": "Restaurant Chez Nany"},
        "to": [{"email": reservation["client_email"], "name": f"{reservation['client_firstname']} {reservation['client_lastname']}"}],
        "subject": f"Confirmation de votre réservation chez Chez Nany - {date_fr} à {time_fr}",
        "htmlContent": html_content
    }

    headers = {
        "accept": "application/json",
        "api-key": BREVO_API_KEY,
        "content-type": "application/json"
    }

    try:
        res = httpx.post("https://api.brevo.com/v3/smtp/email", json=payload, headers=headers, timeout=10.0)
        if res.status_code not in (200, 201, 202):
            print(f"❌ Erreur Brevo ({res.status_code}) : {res.text}")
        else:
            print(f"✅ Mail envoyé à {reservation['client_email']}")
    except Exception as e:
        print(f"❌ Exception lors de l'envoi du mail : {str(e)}")

@app.get("/")
def read_root():
    return {
        "status": "online",
        "restaurant": "Chez Nany",
        "reopening_date": REOPENING_DATE.isoformat()
    }

@app.get("/api/tables")
def get_tables():
    try:
        response = supabase.table("restaurant_tables").select("*").eq("is_active", True).execute()
        return response.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur BDD: {str(e)}")

@app.post("/api/reservations", status_code=status.HTTP_201_CREATED)
def create_reservation(payload: ReservationCreate, background_tasks: BackgroundTasks):
    try:
        req_date = payload.reservation_date.isoformat()
        req_time = payload.reservation_time
        
        if req_time.hour < 16:
            time_start, time_end = "00:00:00", "15:59:59"
        else:
            time_start, time_end = "16:00:00", "23:59:59"

        tables_res = supabase.table("restaurant_tables").select("*").eq("is_active", True).execute()
        tables = tables_res.data

        if not tables:
            raise HTTPException(status_code=500, detail="Aucune table configurée dans le restaurant.")

        total_restaurant_capacity = sum(t["capacity"] for t in tables)

        existing_res = supabase.table("reservations") \
            .select("people_count, status") \
            .eq("reservation_date", req_date) \
            .gte("reservation_time", time_start) \
            .lte("reservation_time", time_end) \
            .neq("status", "cancelled") \
            .execute()
        
        already_booked_seats = sum(r["people_count"] for r in existing_res.data)

        if already_booked_seats + payload.people_count > total_restaurant_capacity:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Désolé, le restaurant est complet pour ce service."
            )

        reservation_data = {
            "client_firstname": payload.client_firstname,
            "client_lastname": payload.client_lastname,
            "client_email": payload.client_email,
            "client_phone": payload.client_phone,
            "reservation_date": req_date,
            "reservation_time": req_time.isoformat(),
            "people_count": payload.people_count,
            "is_terrace": payload.is_terrace,
            "status": "confirmed",
            "notes": payload.notes
        }

        insert_res = supabase.table("reservations").insert(reservation_data).execute()

        if not insert_res.data:
            raise HTTPException(status_code=500, detail="Échec de l'enregistrement de la réservation.")

        created_reservation = insert_res.data[0]
        background_tasks.add_task(send_confirmation_email, created_reservation)

        return {
            "message": "Réservation confirmée avec succès ! Un e-mail de confirmation vous a été envoyé.",
            "reservation": created_reservation
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur interne : {str(e)}")

@app.get("/api/reservations", dependencies=[Security(verify_admin_key)])
def get_all_reservations():
    try:
        response = supabase.table("reservations") \
            .select("*") \
            .order("reservation_date", desc=True) \
            .order("reservation_time", desc=True) \
            .execute()
        return response.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur BDD: {str(e)}")

@app.delete("/api/reservations/{reservation_id}", dependencies=[Security(verify_admin_key)])
def delete_reservation(reservation_id: int):
    try:
        response = supabase.table("reservations") \
            .update({"status": "cancelled"}) \
            .eq("id", reservation_id) \
            .execute()
            
        if not response.data:
            raise HTTPException(status_code=404, detail="Réservation introuvable.")
            
        return {"message": f"La réservation {reservation_id} a bien été annulée."}
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur interne : {str(e)}")

@app.post("/api/client/reservations/search")
def search_client_reservations(auth: ClientAuth):
    try:
        response = supabase.table("reservations") \
            .select("*") \
            .eq("client_email", auth.client_email) \
            .eq("client_phone", auth.client_phone) \
            .order("reservation_date", desc=True) \
            .order("reservation_time", desc=True) \
            .execute()
        return response.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur BDD: {str(e)}")

@app.post("/api/client/reservations/{reservation_id}/cancel")
def cancel_client_reservation(reservation_id: int, auth: ClientAuth):
    try:
        check = supabase.table("reservations").select("*").eq("id", reservation_id).execute()
        if not check.data:
            raise HTTPException(status_code=404, detail="Réservation introuvable.")
        
        res = check.data[0]
        if res["client_email"] != auth.client_email or res["client_phone"] != auth.client_phone:
            raise HTTPException(status_code=403, detail="Vous n'êtes pas autorisé à annuler cette réservation.")
        
        if res["status"] == "cancelled":
            raise HTTPException(status_code=400, detail="Cette réservation est déjà annulée.")

        update = supabase.table("reservations").update({"status": "cancelled"}).eq("id", reservation_id).execute()
        return {"message": "Votre réservation a été annulée avec succès."}
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur interne: {str(e)}")

@app.post("/api/tables", dependencies=[Security(verify_admin_key)])
def create_table(table: TableCreate):
    try:
        location_name = "Terrasse" if table.is_terrace else "Intérieur"
        auto_name = f"Table {table.capacity}p ({location_name})"

        table_data = {
            "name": auto_name,
            "capacity": table.capacity,
            "is_terrace": table.is_terrace,
            "is_active": table.is_active
        }

        res = supabase.table("restaurant_tables").insert(table_data).execute()
        return res.data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur BDD: {str(e)}")

@app.put("/api/tables/{table_id}", dependencies=[Security(verify_admin_key)])
def update_table(table_id: int, table: TableCreate):
    try:
        response = supabase.table("restaurant_tables").update(table.model_dump()).eq("id", table_id).execute()
        if not response.data:
            raise HTTPException(status_code=404, detail="Table introuvable")
        return {"message": "Table mise à jour"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/tables/{table_id}", dependencies=[Security(verify_admin_key)])
def delete_table(table_id: int):
    try:
        response = supabase.table("restaurant_tables").delete().eq("id", table_id).execute()
        return {"message": "Table supprimée"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))