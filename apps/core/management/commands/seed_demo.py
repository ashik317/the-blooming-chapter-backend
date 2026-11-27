"""python manage.py seed_demo  — creates an admin, a demo customer and sample books, menu and flowers."""
import os
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand

from apps.books.models import Author, Book, Category
from apps.cafe.models import MenuCategory, MenuItem
from apps.flowers.models import Flower, FlowerCategory


def simple_pdf(title, pages=12):
    """Build a small valid multi-page PDF with text, no extra libraries needed."""
    objs, kids = [], []
    font_id = 3
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(None)  # pages placeholder
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for n in range(1, pages + 1):
        text = f"BT /F1 24 Tf 72 720 Td ({title}) Tj ET BT /F1 14 Tf 72 680 Td (Page {n} of {pages}) Tj ET".encode()
        objs.append(b"<< /Length %d >>\nstream\n" % len(text) + text + b"\nendstream")
        content_id = len(objs)
        objs.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents %d 0 R /Resources << /Font << /F1 %d 0 R >> >> >>"
            % (content_id, font_id)
        )
        kids.append(len(objs))
    objs[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(kids))
    out, offsets = bytearray(b"%PDF-1.4\n"), []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


class Command(BaseCommand):
    help = "Seed demo data for The Blooming Chapter"

    def handle(self, *args, **opts):
        User = get_user_model()
        admin_email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "admin@thebloomingchapter.local")
        admin_pass = os.environ.get("DJANGO_SUPERUSER_PASSWORD", "Admin@12345")

        # Director (superuser): create_superuser sets role=DIRECTOR and is_email_verified=True
        if not User.objects.filter(email__iexact=admin_email).exists():
            User.objects.create_superuser(admin_email, admin_pass, first_name="Shop", last_name="Admin")
            self.stdout.write(f"Admin: {admin_email} / {admin_pass}")

        # Customer: create_user sets role=CUSTOMER
        if not User.objects.filter(email__iexact="reader@thebloomingchapter.local").exists():
            User.objects.create_user(
                "reader@thebloomingchapter.local",
                "Reader@12345",
                first_name="Demo",
                last_name="Reader",
                is_email_verified=True,
                phone="01700000000",
            )
            self.stdout.write("Customer: reader@thebloomingchapter.local / Reader@12345")

        cats = {n: Category.objects.get_or_create(name=n)[0] for n in ["Fiction", "Poetry", "Bangla Literature", "Self-help", "Children"]}
        authors = {n: Author.objects.get_or_create(name=n)[0] for n in ["Rabindranath Tagore", "Kazi Nazrul Islam", "Humayun Ahmed", "Jane Austen"]}
        books = [
            ("Gitanjali", "Rabindranath Tagore", ["Poetry", "Bangla Literature"], True, None, "450"),
            ("Pride and Prejudice", "Jane Austen", ["Fiction"], True, None, "550"),
            ("Selected Poems of Nazrul", "Kazi Nazrul Islam", ["Poetry", "Bangla Literature"], False, "120", "380"),
            ("Evening Stories", "Humayun Ahmed", ["Fiction", "Bangla Literature"], False, "150", "420"),
            ("Small Habits, Big Days", "Humayun Ahmed", ["Self-help"], False, "99", None),
            ("The Flower Garden ABC", "Jane Austen", ["Children"], True, None, "300"),
        ]
        for title, author, cat_names, free, dl, phys in books:
            book, created = Book.objects.get_or_create(
                title=title,
                defaults=dict(
                    author=authors[author], description=f"{title} — a favourite on our shelves.", is_free_read=free,
                    preview_pages=3, download_price=Decimal(dl) if dl else None,
                    physical_price=Decimal(phys) if phys else None, stock=8 if phys else 0, is_featured=True, page_count=12,
                ),
            )
            if created:
                book.categories.set([cats[c] for c in cat_names])
                book.pdf_file.save(f"{book.slug}.pdf", ContentFile(simple_pdf(title)), save=True)

        hot, cold, food = (MenuCategory.objects.get_or_create(name=n, defaults={"sort_order": i})[0]
                           for i, n in enumerate(["Hot drinks", "Cold drinks", "Bakery"]))
        menu = [
            (hot, "Espresso", "coffee", "160"), (hot, "Cappuccino", "coffee", "250"), (hot, "Cardamom latte", "coffee", "280"),
            (hot, "Masala chai", "tea", "120"), (hot, "Green tea with honey", "tea", "150"),
            (cold, "Iced Americano", "cold", "230"), (cold, "Rose lemonade", "cold", "200"),
            (food, "Butter croissant", "snack", "180"), (food, "Chocolate brownie", "dessert", "190"),
        ]
        for cat, name, kind, price in menu:
            MenuItem.objects.get_or_create(name=name, defaults=dict(category=cat, kind=kind, price=Decimal(price), is_featured=True))

        bouquets, single = (FlowerCategory.objects.get_or_create(name=n)[0] for n in ["Bouquets", "Fresh stems"])
        flowers = [
            (bouquets, "Pink rose bouquet", "pink", "love", "1200", 10), (bouquets, "Birthday sunshine mix", "yellow", "birthday", "950", 8),
            (bouquets, "White lily & rajanigandha", "white", "wedding", "1500", 5), (single, "Red rose (single stem)", "red", "love", "80", 100),
            (single, "Marigold garland", "orange", "festival", "250", 30), (single, "Tuberose bunch", "white", "any", "300", 20),
        ]
        for cat, name, color, occ, price, stock in flowers:
            Flower.objects.get_or_create(name=name, defaults=dict(category=cat, color=color, occasion=occ,
                                                                  price=Decimal(price), stock=stock, is_featured=True))
        self.stdout.write(self.style.SUCCESS("Demo data ready."))