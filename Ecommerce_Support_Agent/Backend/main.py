from fastapi import FastAPI
from pydantic import BaseModel
from Backend.crew import run_support_crew
from Backend.tools import add_to_cart

app = FastAPI(title="Cosmetic E-Commerce Support Agent API")


class ChatRequest(BaseModel):
    session_id: str
    message: str


class DirectCartRequest(BaseModel):
    session_id: str
    product_id: str
    quantity: int = 1


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/chat")
def chat_endpoint(req: ChatRequest):
    reply = run_support_crew(req.session_id, req.message)
    return {"reply": reply}


@app.post("/cart/add")
def direct_add_to_cart(req: DirectCartRequest):
    reply = add_to_cart.run(
        session_id=req.session_id,
        product_id=req.product_id,
        quantity=req.quantity,
    )
    return {"reply": reply}