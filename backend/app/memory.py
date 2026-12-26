from datetime import datetime, timezone

from pymongo import MongoClient

from app import config

client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000)
messages = client["docqa"]["messages"]


def save_message(session_id, role, content, sources=None, kind="document"):
    messages.insert_one({
        "session_id": session_id,
        "role": role,
        "content": content,
        "sources": sources or [],
        "kind": kind,
        "created_at": datetime.now(timezone.utc),
    })


def get_history(session_id, limit=0):
    # limit=0 returns the whole conversation
    cursor = messages.find({"session_id": session_id}, {"_id": 0})
    newest_first = list(cursor.sort("_id", -1).limit(limit))
    return newest_first[::-1]

titles = client["docqa"]["titles"]


def list_chats():
    renamed = {t["session_id"]: t["title"] for t in titles.find()}
    rows = messages.aggregate([
        {"$match": {"role": "user"}},
        {"$sort": {"_id": 1}},
        {"$group": {"_id": "$session_id",
                    "first": {"$first": "$content"},
                    "latest": {"$last": "$_id"}}},
        {"$sort": {"latest": -1}},
    ])
    return [{"session_id": r["_id"],
             "title": renamed.get(r["_id"]) or r["first"][:60]} for r in rows]


def rename_chat(session_id, title):
    titles.update_one({"session_id": session_id},
                      {"$set": {"title": title}}, upsert=True)


def delete_chat(session_id):
    messages.delete_many({"session_id": session_id})
    titles.delete_many({"session_id": session_id})