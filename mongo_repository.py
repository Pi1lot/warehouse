"""MongoDB implementation of the product repository contract."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import replace

from pymongo import MongoClient

from models import Brand, CatalogStats, Category, CategoryStats, Product, ProductPage, ProductQuery
from repository import EntityNotFoundError, ProductRepository

LOGGER = logging.getLogger(__name__)
PRODUCT_COLLECTION_NAME = "product"


class MongoProductRepository(ProductRepository):
    def __init__(self, uri: str, db_name: str) -> None:
        self._uri = uri
        self._db_name = db_name
        self._client = MongoClient(uri)
        self._db = self._client[db_name]
        self._products = self._db[PRODUCT_COLLECTION_NAME]

    def close(self) -> None:
        self._client.close()
        LOGGER.info("close()")

    @staticmethod
    def _bind_entity(entity, factory):
        """Use a name as the entity id in this name-embedded schema."""
        return None if entity is None else factory(id=entity.name, name=entity.name)

    def _encode_product(self, product: Product) -> dict:
        return {
            "_id": product.id,
            "name": product.name,
            "descr:iption": product.description,
            "category": product.category.name if product.category else None,
            "brand": product.brand.name if product.brand else None,
            "price": product.price,
            "stock": product.stock,
            "rating": product.rating,
            "units_sold": product.units_sold,
            "created_at": product.created_at,
        }

    def _decode_product(self, doc) -> Product:
        created_at = doc["created_at"]
        if created_at.tzinfo is not None:
            created_at = created_at.replace(tzinfo=None)
        return Product(
            id=doc["_id"],
            name=doc["name"],
            description=doc["description"],
            category=self._bind_entity(Category(id=doc["category"], name=doc["category"]), Category)
            if doc.get("category") else None,
            brand=self._bind_entity(Brand(id=doc["brand"], name=doc["brand"]), Brand)
            if doc.get("brand") else None,
            price=doc["price"],
            stock=doc["stock"],
            rating=doc["rating"],
            units_sold=doc["units_sold"],
            created_at=created_at,
        )

    def _decode_products(self, docs) -> list[Product]:
        """Materialize products; category and brand names live in each product."""
        return [self._decode_product(doc) for doc in docs]

    def create_product(self, product: Product) -> Product:
        stored = replace(
            product,
            id=uuid.uuid4().hex,
            category=self._bind_entity(product.category, Category),
            brand=self._bind_entity(product.brand, Brand),
        )
        self._products.insert_one(self._encode_product(stored))
        LOGGER.info("create_product(%r, %s, %d)", product.name, product.price, product.stock)
        return stored

    def create_products(self, products: list[Product]) -> list[Product]:
        LOGGER.info("create_products(%d)", len(products))
        if not products:
            return []
        stored = [
            replace(
                p,
                id=uuid.uuid4().hex,
                category=self._bind_entity(p.category, Category),
                brand=self._bind_entity(p.brand, Brand),
            )
            for p in products
        ]
        self._products.insert_many([self._encode_product(p) for p in stored])
        return stored

    def get_product(self, product_id: str) -> Product | None:
        LOGGER.info("get_product(%r)", product_id)
        if not isinstance(product_id, str) or not product_id:
            return None
        doc = self._products.find_one({"_id": product_id})
        return self._decode_product(doc) if doc else None

    def update_product(self, product: Product) -> Product:
        LOGGER.info("update_product(%r, %r)", product.id, product.name)
        existing = (
            self._products.find_one({"_id": product.id}) if isinstance(product.id, str) else None
        )
        if existing is None:
            raise EntityNotFoundError(f"product id {product.id!r} not found")
        bound = replace(
            product,
            id=existing["_id"],
            created_at=existing["created_at"],
            category=self._bind_entity(product.category, Category),
            brand=self._bind_entity(product.brand, Brand),
        )
        self._products.replace_one({"_id": product.id}, self._encode_product(bound))
        return bound

    def list_products(self, query: ProductQuery) -> ProductPage:
        LOGGER.info("list_products(%r)", query)
        filters = []
        if query.category is not None:
            if self._products.count_documents({"category": query.category}) == 0:
                return self._empty_page(query)
            filters.append({"category": query.category})
        if query.brand is not None:
            if self._products.count_documents({"brand": query.brand}) == 0:
                return self._empty_page(query)
            filters.append({"brand": query.brand})
        if query.price_min is not None:
            filters.append({"price": {"$gte": query.price_min}})
        if query.price_max is not None:
            filters.append({"price": {"$lte": query.price_max}})
        if query.min_rating is not None:
            filters.append({"rating": {"$gte": query.min_rating}})
        if query.in_stock is True:
            filters.append({"stock": {"$gt": 0}})
        elif query.in_stock is False:
            filters.append({"stock": 0})
        if query.search_text is not None:
            needle = re.escape(query.search_text)
            filters.append({"$or": [
                {"name": {"$regex": needle, "$options": "i"}},
                {"description": {"$regex": needle, "$options": "i"}},
            ]})
        selector = {"$and": filters} if filters else {}
        total = self._products.count_documents(selector)
        page_size = max(1, min(100, query.page_size))
        page = max(1, query.page)
        total_pages = (total + page_size - 1) // page_size if total else 0
        start = (page - 1) * page_size
        direction = 1 if query.sort_ascending else -1
        cursor = self._products.find(selector).sort(
            [(query.sort_field, direction), ("_id", 1)]
        ).skip(start).limit(page_size)
        items = self._decode_products(cursor)
        return ProductPage(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    @staticmethod
    def _empty_page(query: ProductQuery) -> ProductPage:
        return ProductPage(
            items=[], total=0, page=max(1, query.page),
            page_size=max(1, min(100, query.page_size)), total_pages=0,
        )

    def delete_product(self, product_id: str) -> None:
        LOGGER.info("delete_product(%r)", product_id)
        result = (
            self._products.delete_one({"_id": product_id}) if isinstance(product_id, str) else None
        )
        if result is None or result.deleted_count == 0:
            raise EntityNotFoundError(f"product id {product_id!r} not found")

    def get_stats(self) -> CatalogStats:
        LOGGER.info("get_stats()")
        products = self._decode_products(self._products.find())
        total = len(products)
        average = sum(p.price for p in products) / total if total else 0.0
        groups: dict[str, list[Product]] = {}
        for product in products:
            if product.category:
                groups.setdefault(product.category.name, []).append(product)
        by_category = {}
        for name in sorted(groups):
            group = groups[name]
            by_category[name] = CategoryStats(
                count=len(group),
                average_price=sum(p.price for p in group) / len(group),
                total_value=sum(p.price * p.stock for p in group),
            )
        return CatalogStats(total=total, average_price=average, by_category=by_category)

    def ensure_indexes(self) -> None:
        LOGGER.info("ensure_indexes()")
        # Exact-name entity resolution and category/brand product filters.
        self._products.create_index([("category", 1)], name="product_category")
        self._products.create_index([("brand", 1)], name="product_brand")
        self._products.create_index([("price", 1)], name="product_price")
        self._products.create_index([("created_at", -1)], name="product_created_at")
        self._products.create_index([("rating", 1)], name="product_rating")
        self._products.create_index([("stock", 1)], name="product_stock")
        # Stable ordering for each supported sort field; _id is the contract tiebreaker.
        for field in ("name", "price", "rating", "units_sold", "created_at"):
            self._products.create_index(
                [(field, 1), ("_id", 1)], name=f"product_sort_{field}_asc"
            )
            self._products.create_index(
                [(field, -1), ("_id", 1)], name=f"product_sort_{field}_desc"
            )

    def _list_entities(self, field, factory):
        names = self._products.distinct(field, {field: {"$type": "string"}})
        return [factory(id=name, name=name) for name in sorted(names)]

    def list_categories(self) -> list[Category]:
        LOGGER.info("list_categories()")
        return self._list_entities("category", Category)

    def get_category(self, category_id: str) -> Category | None:
        LOGGER.info("get_category(%r)", category_id)
        if not isinstance(category_id, str) or not category_id:
            return None
        return Category(id=category_id, name=category_id) if self._products.count_documents(
            {"category": category_id}, limit=1
        ) else None

    def _rename_entity(self, entity_id: str, new_name: str, factory, field: str):
        current = self.get_category(entity_id) if field == "category" else self.get_brand(entity_id)
        if current is None:
            raise EntityNotFoundError(f"entity id {entity_id!r} not found")
        name = new_name.strip()
        if name == current.name:
            return current
        self._products.update_many({field: entity_id}, {"$set": {field: name}})
        return factory(id=name, name=name)

    def rename_category(self, category_id: str, new_name: str) -> Category:
        LOGGER.info("rename_category(%r, %r)", category_id, new_name)
        return self._rename_entity(category_id, new_name, Category, "category")

    def delete_category(self, category_id: str) -> int:
        LOGGER.info("delete_category(%r)", category_id)
        if self.get_category(category_id) is None:
            raise EntityNotFoundError(f"category id {category_id!r} not found")
        result = self._products.update_many({"category": category_id}, {"$set": {"category": None}})
        return result.modified_count

    def list_brands(self) -> list[Brand]:
        LOGGER.info("list_brands()")
        return self._list_entities("brand", Brand)

    def get_brand(self, brand_id: str) -> Brand | None:
        LOGGER.info("get_brand(%r)", brand_id)
        if not isinstance(brand_id, str) or not brand_id:
            return None
        return Brand(id=brand_id, name=brand_id) if self._products.count_documents(
            {"brand": brand_id}, limit=1
        ) else None

    def rename_brand(self, brand_id: str, new_name: str) -> Brand:
        LOGGER.info("rename_brand(%r, %r)", brand_id, new_name)
        return self._rename_entity(brand_id, new_name, Brand, "brand")

    def aggregate_brand(self, brand_id: str) -> int:
        LOGGER.info("delete_brand(%r)")

    def delete_brand(self, brand_id: str) -> int:
        LOGGER.info("delete_brand(%r)", brand_id)
        if self.get_brand(brand_id) is None:
            raise EntityNotFoundError(f"brand id {brand_id!r} not found")
        result = self._products.update_many({"brand": brand_id}, {"$set": {"brand": None}})
        return result.modified_count

 