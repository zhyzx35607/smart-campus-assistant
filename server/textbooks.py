"""Transactional listing and handover operations for the campus textbook exchange."""

from datetime import UTC, datetime

from .models import TextbookListing
from .services import ToolError


def _listing(row):
    item = dict(row)
    item["price"] = float(item["price"])
    return item


def _reservation(row):
    return dict(row) if row is not None else None


def search_textbooks(db, query, status):
    rows = db.execute(
        """SELECT * FROM textbook_listings
           WHERE (? IS NULL OR status = ?)
             AND (? IS NULL OR instr(lower(title || ' ' || course_code || ' ' || coalesce(isbn,'')), lower(?)) > 0)
           ORDER BY CASE status WHEN 'available' THEN 0 WHEN 'reserved' THEN 1 ELSE 2 END,
                    id DESC LIMIT 100""",
        (status, status, query, query),
    )
    return {"items": [_listing(row) for row in rows]}


def get_textbook(db, listing_id):
    row = db.execute("SELECT * FROM textbook_listings WHERE id = ?", (listing_id,)).fetchone()
    if row is None:
        raise ToolError(404, "没有找到这本教材。")
    result = _listing(row)
    active = db.execute(
        "SELECT id, status, buyer_id, reserved_at FROM textbook_reservations WHERE listing_id = ? AND status = 'active'",
        (listing_id,),
    ).fetchone()
    result["active_reservation"] = _reservation(active)
    completed = db.execute(
        """SELECT id, status, buyer_id, reserved_at, completed_at, handover_summary
           FROM textbook_reservations WHERE listing_id = ? AND status = 'completed' ORDER BY id DESC LIMIT 1""",
        (listing_id,),
    ).fetchone()
    result["handover"] = _reservation(completed)
    return result


def create_textbook(db, args: TextbookListing):
    row = db.execute(
        """INSERT INTO textbook_listings
           (seller_id,title,course_code,isbn,condition,price,pickup_area,cover_image)
           VALUES (?,?,?,?,?,?,?,?) RETURNING *""",
        (args.seller_id, args.title, args.course_code, args.isbn, args.condition,
         float(args.price), args.pickup_area, args.cover_image),
    ).fetchone()
    return {"item": _listing(row)}


def my_textbooks(db, student_id):
    rows = db.execute(
        """SELECT l.*,
                  r.id AS reservation_id, r.buyer_id, r.status AS reservation_status,
                  r.reserved_at, r.completed_at, r.handover_summary
           FROM textbook_listings l
           LEFT JOIN textbook_reservations r ON r.id = (
               SELECT id FROM textbook_reservations WHERE listing_id = l.id ORDER BY id DESC LIMIT 1
           )
           WHERE l.seller_id = ? ORDER BY l.id DESC""",
        (student_id,),
    )
    return {"items": [_listing(row) for row in rows]}


def my_reservations(db, student_id):
    rows = db.execute(
        """SELECT r.id AS reservation_id, r.listing_id, r.buyer_id,
                  r.status AS reservation_status, r.reserved_at, r.completed_at, r.handover_summary,
                  l.seller_id, l.title, l.course_code, l.isbn, l.condition, l.price,
                  l.pickup_area, l.cover_image, l.status AS listing_status
           FROM textbook_reservations r JOIN textbook_listings l ON l.id = r.listing_id
           WHERE r.buyer_id = ? ORDER BY r.id DESC LIMIT 100""",
        (student_id,),
    )
    return {"items": [_listing(row) for row in rows]}


def reserve_textbook(db, listing_id, buyer_id):
    listing = db.execute("SELECT * FROM textbook_listings WHERE id = ?", (listing_id,)).fetchone()
    if listing is None:
        raise ToolError(404, "没有找到这本教材。")
    if listing["seller_id"] == buyer_id:
        raise ToolError(403, "不能预约自己发布的教材。")
    if listing["status"] != "available":
        raise ToolError(409, "这本教材当前不可预约。")
    reservation = db.execute(
        "INSERT INTO textbook_reservations (listing_id,buyer_id) VALUES (?,?) RETURNING *",
        (listing_id, buyer_id),
    ).fetchone()
    db.execute("UPDATE textbook_listings SET status = 'reserved' WHERE id = ?", (listing_id,))
    return {"item": _reservation_detail(db, reservation["id"])}


def cancel_reservation(db, listing_id, reservation_id, buyer_id):
    reservation = _owned_reservation(db, listing_id, reservation_id)
    if reservation["buyer_id"] != buyer_id:
        raise ToolError(403, "只有预约者可以取消这次预约。")
    return _finish_reservation(db, reservation, "cancelled", "available")


def release_reservation(db, listing_id, reservation_id, seller_id):
    reservation = _owned_reservation(db, listing_id, reservation_id)
    if reservation["seller_id"] != seller_id:
        raise ToolError(403, "只有卖家可以释放这次预约。")
    return _finish_reservation(db, reservation, "released", "available")


def confirm_handover(db, listing_id, reservation_id, seller_id):
    reservation = _owned_reservation(db, listing_id, reservation_id)
    if reservation["seller_id"] != seller_id:
        raise ToolError(403, "只有卖家可以确认交接。")
    if reservation["status"] != "active" or reservation["listing_status"] != "reserved":
        raise ToolError(409, "这次预约已结束或教材状态已变化。")
    completed_at = datetime.now(UTC).isoformat(timespec="seconds")
    summary = (
        f"买家 {reservation['buyer_id']} 已在 {reservation['pickup_area']} 与 "
        f"卖家 {reservation['seller_id']} 完成交接，确认时间 {completed_at}。"
    )
    db.execute(
        """UPDATE textbook_reservations
           SET status='completed', completed_at=?, handover_summary=? WHERE id=?""",
        (completed_at, summary, reservation_id),
    )
    db.execute("UPDATE textbook_listings SET status='sold' WHERE id=?", (listing_id,))
    return {"item": _reservation_detail(db, reservation_id)}


def _owned_reservation(db, listing_id, reservation_id):
    row = db.execute(
        """SELECT r.*, l.seller_id, l.status AS listing_status, l.pickup_area
           FROM textbook_reservations r JOIN textbook_listings l ON l.id = r.listing_id
           WHERE r.id = ? AND r.listing_id = ?""",
        (reservation_id, listing_id),
    ).fetchone()
    if row is None:
        raise ToolError(404, "没有找到这次教材预约。")
    return row


def _finish_reservation(db, reservation, reservation_status, listing_status):
    if reservation["status"] != "active" or reservation["listing_status"] != "reserved":
        raise ToolError(409, "这次预约已结束或教材状态已变化。")
    db.execute(
        "UPDATE textbook_reservations SET status=? WHERE id=?",
        (reservation_status, reservation["id"]),
    )
    db.execute("UPDATE textbook_listings SET status=? WHERE id=?", (listing_status, reservation["listing_id"]))
    return {"item": _reservation_detail(db, reservation["id"])}


def _reservation_detail(db, reservation_id):
    row = db.execute(
        """SELECT r.id AS reservation_id, r.listing_id, r.buyer_id,
                  r.status AS reservation_status, r.reserved_at, r.completed_at, r.handover_summary,
                  l.seller_id, l.title, l.course_code, l.isbn, l.condition, l.price,
                  l.pickup_area, l.cover_image, l.status AS listing_status
           FROM textbook_reservations r JOIN textbook_listings l ON l.id=r.listing_id
           WHERE r.id=?""",
        (reservation_id,),
    ).fetchone()
    item = _listing(row)
    item["id"] = reservation_id
    return item
