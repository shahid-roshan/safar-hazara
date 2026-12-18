import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# .env file se DATABASE_URL parhta hai (password code mein nahi likhte)
load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not set. Create a .env file in the backend folder (see .env.example).")

# Neon "postgresql://" deta hai. Hum psycopg (naya driver) istemal karte hain, isliye naam theek karte hain.
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

# pool_pre_ping: serverless instance so kar jaagta hai aur Neon bhi
# khaali connection band kar deta hai. Bina check ke pehli request usi
# mare hue connection par ja kar 500 de deti thi aur dusri request
# theek chalti thi. Ab connection istemal se pehle halka sa check
# hota hai; mara hua ho to naya ban jata hai, user ko pata bhi nahi
# chalta. pool_recycle purane connection ko waqt par badal deta hai.
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=300)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass
