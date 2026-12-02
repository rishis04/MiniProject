"""Seed fictional sample records for local/faculty prototype demonstration.

All records created by this script are fictional and for academic demo only.
Safe to re-run: skips any email that already exists in the database.
"""

from datetime import datetime, timezone

from app import create_app, db
from app.models import BloodRequest, CommunityActivity, DonorProfile, User

SAMPLE_DONORS = [
    # (full_name, email, city, locality, blood_group, availability, is_searchable)
    ("Donor B (Sample)", "donor.b@demo.local", "Bengaluru", "Indiranagar", "O+", "Available", True),
    ("Donor C (Sample - Opted Out)", "donor.c@demo.local", "Bengaluru", "Koramangala", "O+", "Available", False),
    ("Aarav Nair (Sample)", "aarav.nair@demo.local", "Bengaluru", "Jayanagar", "A+", "Available", True),
    ("Diya Sharma (Sample)", "diya.sharma@demo.local", "Bengaluru", "Malleshwaram", "A-", "Available", True),
    ("Karthik Rao (Sample)", "karthik.rao@demo.local", "Bengaluru", "Whitefield", "B+", "Available", True),
    ("Sneha Kulkarni (Sample)", "sneha.k@demo.local", "Bengaluru", "HSR Layout", "B-", "Unavailable", True),
    ("Rohan Verma (Sample)", "rohan.verma@demo.local", "Bengaluru", "Yelahanka", "AB+", "Available", True),
    ("Meera Iyer (Sample)", "meera.iyer@demo.local", "Bengaluru", "Rajajinagar", "AB-", "Unspecified", True),
    ("Vikram Gowda (Sample)", "vikram.gowda@demo.local", "Bengaluru", "BTM Layout", "O-", "Available", True),
    ("Ananya Shetty (Sample)", "ananya.shetty@demo.local", "Bengaluru", "Hebbal", "O+", "Available", True),
    ("Pranav Joshi (Sample)", "pranav.joshi@demo.local", "Mysuru", "Vijayanagar", "A+", "Available", True),
    ("Kavya Hegde (Sample)", "kavya.hegde@demo.local", "Mysuru", "Kuvempunagar", "B+", "Available", True),
    ("Nikhil Kamath (Sample)", "nikhil.kamath@demo.local", "Mysuru", "Gokulam", "O+", "Unavailable", True),
    ("Pooja Bhat (Sample)", "pooja.bhat@demo.local", "Mysuru", "Saraswathipuram", "AB+", "Available", True),
    ("Siddharth Menon (Sample)", "siddharth.m@demo.local", "Mangaluru", "Bejai", "O-", "Available", True),
    ("Nandini Alva (Sample)", "nandini.alva@demo.local", "Mangaluru", "Kadri", "A+", "Available", True),
    ("Harish Patil (Sample)", "harish.patil@demo.local", "Hubballi", "Vidyanagar", "B+", "Available", True),
    ("Ishita Desai (Sample)", "ishita.desai@demo.local", "Hubballi", "Keshwapur", "O+", "Unspecified", True),
]


def seed_demo_data():
    app = create_app()
    with app.app_context():
        db.create_all()
        now = datetime.now(timezone.utc)
        added_donors = 0

        # Ensure Requester A exists
        requester_a = User.query.filter_by(email="requester.a@demo.local").first()
        if requester_a is None:
            requester_a = User(
                full_name="Requester A (Sample)",
                email="requester.a@demo.local",
                city="Bengaluru",
                consent_at=now,
            )
            requester_a.set_password("DemoPass123!")
            db.session.add(requester_a)
            db.session.flush()

            db.session.add(
                BloodRequest(
                    requester_id=requester_a.id,
                    patient_alias="Sample Patient Alias",
                    required_blood_group="O+",
                    city="Bengaluru",
                    hospital_name="Sample City Hospital",
                    units_requested=1,
                    urgency="Normal",
                    description="Fictional sample request for prototype demonstration.",
                    status="Open",
                )
            )

        # Ensure all sample donors exist
        for full_name, email, city, locality, bg, availability, is_searchable in SAMPLE_DONORS:
            user = User.query.filter_by(email=email).first()
            if user is None:
                user = User(
                    full_name=full_name,
                    email=email,
                    city=city,
                    consent_at=now,
                )
                user.set_password("DemoPass123!")
                db.session.add(user)
                db.session.flush()

            if user.donor_profile is None:
                db.session.add(
                    DonorProfile(
                        user_id=user.id,
                        blood_group=bg,
                        city=city,
                        locality=locality,
                        availability=availability,
                        is_searchable=is_searchable,
                    )
                )
                db.session.add(
                    CommunityActivity(
                        user_id=user.id,
                        activity_type="Profile completed",
                        description="Completed voluntary donor profile (sample)",
                        points=10,
                    )
                )
                added_donors += 1

        db.session.commit()
        total_searchable = DonorProfile.query.filter_by(is_searchable=True).count()
        print(f"Added {added_donors} new fictional donor profiles.")
        print(f"Total searchable (opted-in) donor profiles in database: {total_searchable}")
        print("Demo login credentials (password for all: DemoPass123!):")
        print("  Requester A: requester.a@demo.local")
        print("  Donor B:     donor.b@demo.local")


if __name__ == "__main__":
    seed_demo_data()
