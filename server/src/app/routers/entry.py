import logging
import math
from uuid import UUID
from pydantic import AwareDatetime
from fastapi import APIRouter, status, Depends, HTTPException, Query
from typing import Annotated, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload
from app.core.database import get_db
from app.schemas.base import BaseResponse
from app.schemas.entry import EntryCreate, EntryResponse, EntryUpdatePaid
from app import models
from app.core.auth import CurrentUser, get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/entries", tags=["Entries"])

# Todo Bulk add entries code removal
@router.post(
    "/bulk",
    status_code=status.HTTP_201_CREATED,
    response_model=BaseResponse,
    description="Add multiple entries from local storage migration",
)
async def bulk_add_entries(
    entries: List[EntryCreate],
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    logger.info("Incoming bulk entries payload: %s",
                [e.model_dump() for e in entries])
    result = await db.execute(select(models.User).where(models.User.id == current_user.user_id))
    user = result.scalars().first()
    if not user or not user.business_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User or business not found"
        )

    # Pre-fetch all customers for this business to quickly map customer_name -> customer
    cust_res = await db.execute(
        select(models.Customer).where(
            models.Customer.business_id == user.business_id)
    )
    all_customers = cust_res.scalars().all()
    customers_by_name = {}
    for c in all_customers:
        customers_by_name[c.name.strip().lower()] = c
        customers_by_name[c.name.strip().rstrip(".").strip().lower()] = c
        customers_by_name[c.name.replace(".", "").strip().lower()] = c
    customers_by_browser_id = {
        c.id_in_browser: c for c in all_customers if c.id_in_browser is not None}

    # Pre-fetch all items for this business to quickly map cloth_name/id -> item
    item_res = await db.execute(
        select(models.Item).where(
            models.Item.business_id == user.business_id,
            models.Item.deleted_at.is_(None),
        )
    )
    all_items = item_res.scalars().all()
    items_by_name = {i.name.strip().lower(): i for i in all_items}
    items_by_uuid = {str(i.id): i for i in all_items}
    items_by_browser_id = {
        i.id_in_browser: i for i in all_items if i.id_in_browser is not None}

    # Check for already migrated entries by id_in_browser to avoid duplicates
    existing_browser_ids = set()
    browser_ids_in_payload = [
        e.id_in_browser for e in entries if e.id_in_browser is not None]
    if browser_ids_in_payload:
        existing_res = await db.execute(
            select(models.Entry.id_in_browser)
            .join(models.Customer)
            .where(
                models.Customer.business_id == user.business_id,
                models.Entry.id_in_browser.in_(browser_ids_in_payload),
            )
        )
        existing_browser_ids = set(existing_res.scalars().all())

    # ===== TEMP MIGRATION FIX START (remove after migration) =====
    CUSTOMER_NAME_FIXES = {
        "mr. tuky": "Master Tuky",
        "mr afeez opeyemi.": "Mr Afeez Opeyemi",
    }
    # ===== TEMP MIGRATION FIX END =====

    for entry_data in entries:
        # Skip if already migrated
        if entry_data.id_in_browser is not None and entry_data.id_in_browser in existing_browser_ids:
            continue

        # ===== TEMP MIGRATION FIX START (remove after migration) =====
        entry_data.customer_name = CUSTOMER_NAME_FIXES.get(
            entry_data.customer_name.strip().lower(),
            entry_data.customer_name,
        )
        # ===== TEMP MIGRATION FIX END =====

        # Find customer (stripping fullstops if present)
        clean_name = entry_data.customer_name.strip().lower()
        dot_stripped_name = entry_data.customer_name.strip().rstrip(".").strip().lower()
        dot_removed_name = entry_data.customer_name.replace(
            ".", "").strip().lower()

        customer = (
            customers_by_name.get(clean_name)
            or customers_by_name.get(dot_stripped_name)
            or customers_by_name.get(dot_removed_name)
        )
        if not customer and entry_data.id_in_browser and entry_data.id_in_browser in customers_by_browser_id:
            customer = customers_by_browser_id[entry_data.id_in_browser]

        if not customer:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Customer '{entry_data.customer_name}' not found. Please ensure all customers are migrated first."
            )

        new_entry = models.Entry(
            collection_mode=entry_data.collection_mode,
            discount_price=entry_data.discount_price,
            delivery_fee=entry_data.delivery_fee,
            paid=entry_data.paid,
            customer_id=customer.id,
            due_date=entry_data.due_date,
            id_in_browser=entry_data.id_in_browser,
        )
        if entry_data.created_at:
            new_entry.created_at = entry_data.created_at

        db.add(new_entry)
        await db.flush()

        for item_data in entry_data.items:
            # Find item
            item = None
            if item_data.cloth_id:
                if item_data.cloth_id in items_by_uuid:
                    item = items_by_uuid[item_data.cloth_id]
                elif item_data.cloth_id.isdigit() and int(item_data.cloth_id) in items_by_browser_id:
                    item = items_by_browser_id[int(item_data.cloth_id)]

            if not item:
                item = items_by_name.get(item_data.cloth_name.strip().lower())

            if not item:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Clothing item '{item_data.cloth_name}' not found. Please ensure all clothes are migrated first."
                )

            # In localStorage, entry items only have washing price, so tick only wash
            new_entry_item = models.EntryItem(
                entry_id=new_entry.id,
                item_id=item.id,
                quantity=item_data.quantity,
                wash=True,
                iron=False,
                starch=False,
                unit_price=models.EntryItem.price_for(
                    item, wash=True, iron=False, starch=False),
            )
            db.add(new_entry_item)

    try:
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    return BaseResponse(message="Entries migrated successfully")
@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=BaseResponse,
    description="Create a new entry",
)
async def create_entry(
    entry_data: EntryCreate,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(models.User).where(models.User.id == current_user.user_id))
    user = result.scalars().first()
    if not user or not user.business_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User or business not found"
        )

    # 1. Resolve Customer: first by customer_id if valid UUID, otherwise by name
    customer = None
    if entry_data.customer_id:
        try:
            import uuid
            cust_uuid = uuid.UUID(entry_data.customer_id)
            cust_res = await db.execute(
                select(models.Customer).where(
                    models.Customer.id == cust_uuid,
                    models.Customer.business_id == user.business_id,
                )
            )
            customer = cust_res.scalars().first()
        except ValueError:
            pass

    if not customer:
        cust_name = entry_data.customer_name.strip().lower()
        cust_res = await db.execute(
            select(models.Customer).where(
                models.Customer.business_id == user.business_id,
                func.lower(models.Customer.name) == cust_name,
            )
        )
        customer = cust_res.scalars().first()

    if not customer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Customer '{entry_data.customer_name}' not found. Please select an existing customer."
        )

    # 2. Create Entry
    new_entry = models.Entry(
        collection_mode=entry_data.collection_mode,
        discount_price=entry_data.discount_price,
        delivery_fee=entry_data.delivery_fee,
        paid=entry_data.paid,
        customer_id=customer.id,
        due_date=entry_data.due_date,
        id_in_browser=entry_data.id_in_browser,
    )
    if entry_data.created_at:
        new_entry.created_at = entry_data.created_at

    db.add(new_entry)
    await db.flush()

    # 3. Add Entry Items
    for item_data in entry_data.items:
        item = None
        if item_data.cloth_id:
            try:
                import uuid
                item_uuid = uuid.UUID(item_data.cloth_id)
                item_res = await db.execute(
                    select(models.Item).where(
                        models.Item.id == item_uuid,
                        models.Item.business_id == user.business_id,
                        models.Item.deleted_at.is_(None),
                    )
                )
                item = item_res.scalars().first()
            except ValueError:
                pass

        if not item:
            item_res = await db.execute(
                select(models.Item).where(
                    models.Item.business_id == user.business_id,
                    models.Item.deleted_at.is_(None),
                    func.lower(models.Item.name) == item_data.cloth_name.strip().lower(),
                )
            )
            item = item_res.scalars().first()

        if not item:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Clothing item '{item_data.cloth_name}' not found."
            )

        new_entry_item = models.EntryItem(
            entry_id=new_entry.id,
            item_id=item.id,
            quantity=item_data.quantity,
            wash=item_data.wash,
            iron=item_data.iron,
            starch=item_data.starch,
            unit_price=models.EntryItem.price_for(
                item, item_data.wash, item_data.iron, item_data.starch),
        )
        db.add(new_entry_item)

    try:
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    return BaseResponse(
        message="Entry created successfully",
        data={"id": str(new_entry.id)}
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse,
    description="Get all entries for the business with pagination",
)
async def get_entries(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(10, ge=1, le=100, description="Items per page"),
    status: Optional[str] = Query(None, description="Filter by status (paid, unpaid)"),
    search: Optional[str] = Query(None, description="Search by customer name"),
    customer_id: Optional[UUID] = Query(None, description="Only entries for this customer"),
    due_from: Optional[AwareDatetime] = Query(
        None, description="Only entries due at or after this time, soonest first"),
    due_before: Optional[AwareDatetime] = Query(
        None, description="Only entries due before this time, soonest first"),
):
    result = await db.execute(select(models.User).where(models.User.id == current_user.user_id))
    user = result.scalars().first()
    if not user or not user.business_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User or business not found"
        )

    base_conditions = [models.Customer.business_id == user.business_id]
    if status == "paid":
        base_conditions.append(models.Entry.paid == True)
    elif status == "unpaid":
        base_conditions.append(models.Entry.paid == False)

    if customer_id:
        base_conditions.append(models.Entry.customer_id == customer_id)

    order_by = [
        models.Entry.created_at.desc(),
        models.Entry.id_in_browser.desc().nullslast(),
        models.Entry.id.desc(),
    ]
    if due_from:
        base_conditions.append(models.Entry.due_date >= due_from)
    if due_before:
        base_conditions.append(models.Entry.due_date < due_before)
    if due_from or due_before:
        order_by.insert(0, models.Entry.due_date.asc())

    if search and search.strip():
        term = f"%{search.strip()}%"
        base_conditions.append(models.Customer.name.ilike(term))

    count_stmt = (
        select(func.count(models.Entry.id))
        .join(models.Customer)
        .where(*base_conditions)
    )
    total_items = (await db.execute(count_stmt)).scalar() or 0
    total_pages = math.ceil(total_items / limit) if total_items > 0 else 1

    offset = (page - 1) * limit
    stmt = (
        select(models.Entry)
        .join(models.Customer)
        .where(*base_conditions)
        .options(
            selectinload(models.Entry.customer),
            selectinload(models.Entry.entry_items).selectinload(
                models.EntryItem.item),
        )
        .order_by(*order_by)
        .offset(offset)
        .limit(limit)
    )
    entries_result = await db.execute(stmt)
    entries = entries_result.scalars().all()

    formatted_entries = []
    for entry in entries:
        subtotal = 0
        items_list = []
        for ei in entry.entry_items:
            line_price = ei.unit_price * ei.quantity
            subtotal += line_price
            items_list.append({
                "id": str(ei.id),
                "item_id": str(ei.item_id),
                "cloth_name": ei.item.name,
                "quantity": ei.quantity,
                "wash": ei.wash,
                "iron": ei.iron,
                "starch": ei.starch,
                "price": line_price,
            })

        total_price = subtotal - entry.discount_price + entry.delivery_fee
        if total_price < 0:
            total_price = 0

        formatted_entries.append({
            "id": str(entry.id),
            "customer_name": entry.customer.name,
            "customer_id": str(entry.customer_id),
            "customer_phone": entry.customer.phone_number,
            "customer_address": entry.customer.address,
            "items": items_list,
            "due_date": entry.due_date.isoformat() if entry.due_date else None,
            "collection_mode": entry.collection_mode.value if hasattr(entry.collection_mode, "value") else str(entry.collection_mode),
            "delivery_fee": entry.delivery_fee,
            "discount_price": entry.discount_price,
            "paid": entry.paid,
            "price": total_price,
            "id_in_browser": entry.id_in_browser,
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
        })

    return BaseResponse(
        message="Entries retrieved successfully",
        data={
            "items": formatted_entries,
            "meta": {
                "page": page,
                "limit": limit,
                "total_items": total_items,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_previous": page > 1,
            },
        },
    )


@router.get(
    "/stats",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse,
    description="Get entry counts for the whole business",
)
async def get_entry_stats(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(models.User).where(models.User.id == current_user.user_id))
    user = result.scalars().first()
    if not user or not user.business_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User or business not found"
        )

    counts = (await db.execute(
        select(
            func.count(models.Entry.id).label("total"),
            func.count(models.Entry.id).filter(
                models.Entry.paid.is_(True)).label("paid"),
        )
        .join(models.Customer)
        .where(models.Customer.business_id == user.business_id)
    )).one()

    return BaseResponse(
        message="Entry stats retrieved successfully",
        data={
            "total": counts.total,
            "paid": counts.paid,
            "unpaid": counts.total - counts.paid,
        },
    )


@router.patch(
    "/{entry_id}/status",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse,
    description="Update an entry paid status",
)
async def update_entry_status(
    entry_id: str,
    paid_update: EntryUpdatePaid,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(models.User).where(models.User.id == current_user.user_id))
    user = result.scalars().first()
    if not user or not user.business_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User or business not found"
        )

    import uuid
    try:
        entry_uuid = uuid.UUID(entry_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid entry ID")

    entry_res = await db.execute(
        select(models.Entry)
        .join(models.Customer)
        .where(
            models.Entry.id == entry_uuid,
            models.Customer.business_id == user.business_id,
        )
    )
    entry = entry_res.scalars().first()
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found")

    entry.paid = paid_update.paid
    try:
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    return BaseResponse(message="Entry status updated successfully")


@router.delete(
    "/{entry_id}",
    status_code=status.HTTP_200_OK,
    response_model=BaseResponse,
    description="Delete an entry",
)
async def delete_entry(
    entry_id: str,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(models.User).where(models.User.id == current_user.user_id))
    user = result.scalars().first()
    if not user or not user.business_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User or business not found"
        )

    import uuid
    try:
        entry_uuid = uuid.UUID(entry_id)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid entry ID")

    entry_res = await db.execute(
        select(models.Entry)
        .join(models.Customer)
        .where(
            models.Entry.id == entry_uuid,
            models.Customer.business_id == user.business_id,
        )
    )
    entry = entry_res.scalars().first()
    if not entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Entry not found")

    await db.delete(entry)
    try:
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

    return BaseResponse(message="Entry deleted successfully")
