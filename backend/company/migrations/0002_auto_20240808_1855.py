from django.db import migrations


def populate_data(apps, schema_editor):
    Company = apps.get_model('company','Company')
    BusinessTime = apps.get_model('company','BusinessTime')

    Company.objects.create(
        name = 'Microworld International',
        capital = 0,
        start_date = '2020',
        ceo = 'Aftab Alam',
        address = 'PutaliSadak, Kathmandu',
        description = 'Your First Choice For Techs',
        pan = '1111111111',
        contact_email = 'contact@microworld.com.np',
        support_email = 'support@microworld.com.np',
        mail_email = 'mail@microworld.com.np',
        contact1 = '0000000000',
        contact2 = '1111111111',
    )

    BusinessTime.objects.bulk_create([
        BusinessTime(day = 'Sunday'),
        BusinessTime(day = 'Monday'),
        BusinessTime(day = 'Tuesday'),
        BusinessTime(day = 'Wednesday'),
        BusinessTime(day = 'Thursday'),
        BusinessTime(day = 'Friday'),
        BusinessTime(day = 'Saturday'),
    ])

def revert_data(apps, schema_editor):
    pass

class Migration(migrations.Migration):

    dependencies = [
        ('company', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(populate_data, revert_data)
    ]
