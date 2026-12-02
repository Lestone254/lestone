from django.db import migrations

SERVICE = """# Service Agreement

**Date:** {date}

**Between:** {provider} ("the Provider"), {provider_email}

**And:** {client_company} ("the Client"), represented by {client_name}, {client_email}

**Project:** {project}

## 1. The work
The Provider will deliver the work described in the accepted proposal for this project, in the milestones listed there. Anything not in the proposal is outside this agreement and can be added through a change request.

## 2. Fees and payment
1. The Client pays the amount set for each milestone, as invoiced through the client portal.
2. Invoices are due within 7 days unless the invoice says otherwise.
3. The Provider may pause work while an invoice is more than 14 days overdue.

## 3. Sign-off
When a milestone is ready, the Client reviews it in the portal and either approves it or asks for changes. A milestone not approved or questioned within 7 days of being sent for sign-off counts as approved.

## 4. Changes
Changes to scope, cost or deadlines are agreed through a change request. Once the Client approves a quote, it becomes a signed extension to this agreement.

## 5. The Client's part
The Client provides the information, content, access and timely feedback the work needs. Delays on the Client's side move the deadlines by the same amount.

## 6. Ownership
Once all invoices for the project are paid, the Client owns the finished deliverables made for them. The Provider keeps ownership of their general tools, libraries and know-how, and may mention the project in their portfolio unless the Client asks them not to in writing.

## 7. Confidentiality
Each side keeps the other's non-public information confidential and uses it only for this project.

## 8. Warranty and liability
The Provider will fix defects in delivered work reported within 30 days of sign-off at no charge. Neither side is liable for indirect losses, and the Provider's total liability is limited to the fees paid under this agreement.

## 9. Ending the agreement
Either side may end this agreement with 14 days' written notice. The Client pays for work done up to that date.

## 10. Governing law
This agreement is governed by the laws of Kenya.

By signing electronically in the client portal, the Client confirms they have read and agree to these terms and are authorised to sign for {client_company}.
"""

NDA = """# Mutual Non-Disclosure Agreement

**Date:** {date}

**Between:** {provider}, {provider_email}

**And:** {client_company}, represented by {client_name}, {client_email}

## 1. Purpose
The parties want to discuss and may work together on {project} ("the Purpose"), and will share confidential information to do so.

## 2. Confidential information
Confidential information is any non-public business, technical, financial or personal information one party shares with the other, in any form, whether or not it is marked confidential.

It does not include information that is already public through no fault of the receiving party, that the receiving party already had or develops independently, or that it receives lawfully from someone else.

## 3. Obligations
The receiving party will:
1. use the confidential information only for the Purpose;
2. not share it with anyone except people who need it for the Purpose and are bound by similar confidentiality duties;
3. protect it with at least reasonable care;
4. handle personal data in line with the Kenya Data Protection Act, 2019.

## 4. Required disclosure
If the law or a court requires disclosure, the receiving party may disclose what is required, after telling the other party (where allowed) so they can respond.

## 5. Return of information
On request, each party returns or deletes the other's confidential information, except copies it must keep by law.

## 6. Term
This agreement lasts for 3 years from the date above. Confidentiality duties continue for 3 years after it ends.

## 7. No other obligations
This agreement does not oblige either party to enter into any further agreement or transaction.

## 8. Governing law
This agreement is governed by the laws of Kenya.

By signing electronically in the client portal, {client_name} confirms they agree to these terms and are authorised to sign for {client_company}.
"""

EXTENSION = """# Project Extension / Change Order

**Date:** {date}

**Project:** {project}

**Between:** {provider} and {client_company} (represented by {client_name})

This document extends the existing agreement for the project above.

## What changes
{details}

## Additional fee
{amount}, invoiced through the client portal.

## Additional time
{extra_days} days added to the project deadline.

## Everything else
All other terms of the original agreement stay the same. If this document and the original agreement disagree, this document applies to the work it describes.
"""


def seed(apps, schema_editor):
    AgreementTemplate = apps.get_model("clients", "AgreementTemplate")
    if AgreementTemplate.objects.exists():
        return
    AgreementTemplate.objects.create(name="Service agreement", kind="service", body=SERVICE)
    AgreementTemplate.objects.create(name="Mutual NDA", kind="nda", body=NDA)
    AgreementTemplate.objects.create(name="Project extension", kind="extension", body=EXTENSION)


class Migration(migrations.Migration):

    dependencies = [
        ("clients", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
