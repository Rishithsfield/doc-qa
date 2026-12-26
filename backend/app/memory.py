from datetime import datetime, timezone

from pymongo import MongoClient

from app import config

client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000)
messages = client["docqa"]["messages"]
chats = client["docqa"]["chats"]


def now():
    return datetime.now(timezone.utc)


def touch(session_id, extra=None):
    update = {"$set": {"updated_at": now()}}
    if extra:
        update.update(extra)
    chats.update_one({"session_id": session_id}, update, upsert=True)


def save_message(session_id, role, content, sources=None, kind="document"):
    messages.insert_one({
        "session_id": session_id,
        "role": role,
        "content": content,
        "sources": sources or [],
        "kind": kind,
        "created_at": now(),
    })
    touch(session_id)


def get_history(session_id, limit=0):
    # limit=0 returns the whole conversation
    cursor = messages.find({"session_id": session_id}, {"_id": 0})
    newest_first = list(cursor.sort("_id", -1).limit(limit))
    return newest_first[::-1]


def get_scope(session_id):
    chat = chats.find_one({"session_id": session_id}) or {}
    return {"documents": chat.get("documents", []),
            "use_all": chat.get("use_all", False)}


def set_scope(session_id, documents, use_all):
    touch(session_id)
    chats.update_one({"session_id": session_id},
                     {"$set": {"documents": documents, "use_all": use_all}})


def attach_document(session_id, filename):
    touch(session_id, {"$addToSet": {"documents": filename}})


def detach_document(filename):
    chats.update_many({"documents": filename}, {"$pull": {"documents": filename}})


def count_chats_using(filename):
    return chats.count_documents({"documents": filename})


def list_chats():
    found = {}
    for m in messages.find({}).sort("_id", 1):  # includes older chats
        chat = found.setdefault(m["session_id"], {"title": "", "time": None})
        if m["role"] == "user" and not chat["title"]:
            chat["title"] = m["content"][:60]
        chat["time"] = m.get("created_at") or chat["time"]

    for record in chats.find({}):
        session_id = record["session_id"]
        documents = record.get("documents", [])
        if session_id not in found and not documents and not record.get("title"):
            continue  # nothing worth listing
        chat = found.setdefault(session_id, {"title": "", "time": None})
        chat["title"] = (record.get("title") or chat["title"]
                         or (documents[0] if documents else "New chat"))
        chat["time"] = record.get("updated_at") or chat["time"]

    ordered = sorted(found.items(),
                     key=lambda c: c[1]["time"].timestamp() if c[1]["time"] else 0,
                     reverse=True)
    return [{"session_id": k, "title": v["title"] or "New chat"} for k, v in ordered]


def rename_chat(session_id, title):
    chats.update_one({"session_id": session_id},
                     {"$set": {"title": title}}, upsert=True)


def delete_chat(session_id):
    messages.delete_many({"session_id": session_id})
    chats.delete_many({"session_id": session_id})