import os
import uuid
import requests
import streamlit as st


from dotenv import load_dotenv

load_dotenv()

BACKEND_URL = os.getenv("BACKEND_URL")
if not BACKEND_URL:
    raise ValueError("BACKEND_URL is not set in the .env file.")

st.set_page_config(page_title="Cosmetic Store Support", page_icon="💄")
st.title("💄 Cosmetic E-Commerce Support Agent")

# Preserve session_id from URL query params if clicked from a link
params = st.query_params
if "session_id" in params:
    st.session_state.session_id = params["session_id"]
elif "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid.uuid4())[:8]

if "messages" not in st.session_state:
    st.session_state.messages = []

# Handle "Add to Cart" link clicks
if "add_product" in params:
    product_id = params["add_product"]
    qty = int(params.get("qty", 1))
    try:
        res = requests.post(
            f"{BACKEND_URL}/cart/add",
            json={
                "session_id": st.session_state.session_id,
                "product_id": product_id,
                "quantity": qty,
            },
            timeout=30,
        )
        reply = res.json().get("reply", "Added to cart.")
    except Exception as e:
        reply = f"Error adding product: {e}"

    st.session_state.messages.append({"role": "assistant", "content": reply})
    st.query_params.clear()
    st.rerun()

# Render chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Chat input
if prompt := st.chat_input("Ask about products, place an order, check FAQs, or escalate an issue..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                res = requests.post(
                    f"{BACKEND_URL}/chat",
                    json={"session_id": st.session_state.session_id, "message": prompt},
                    timeout=90,
                )
                reply = res.json().get("reply", "Sorry, something went wrong.")
            except Exception as e:
                reply = f"Connection error: {e}"
            st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})