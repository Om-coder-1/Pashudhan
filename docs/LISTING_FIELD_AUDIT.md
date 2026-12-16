# Listing field audit

Snapshot before the full wizard redesign. Existing records and private evidence remain preserved.

| Model.field | Purpose | Required in form | Visible | Retention / proposed input | Dependencies |
|---|---|---|---|---|---|
| Revision.id | ID | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| Revision.created_at | created at | False | False | Preserve historical value; hide from normal entry | models.py, views.py |
| Revision.updated_at | updated at | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| Revision.map_point | map point | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| Revision.geocoded_address | Map lookup address (private) | False | True | Private hidden metadata | forms.py, models.py |
| Revision.gps_accuracy | GPS accuracy (metres) | False | True | Private hidden metadata | forms.py, models.py |
| Revision.listing | listing | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| Revision.version | version | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py, views.py |
| Revision.author | author | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py, views.py |
| Revision.title | Listing title | True | True | Generate server-side; preserve legacy custom content | forms.py, models.py, services.py, tests.py, views.py |
| Revision.description | Description | True | True | Generate server-side; preserve legacy custom content | forms.py, models.py, tests.py, views.py |
| Revision.content_language | Description language | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| Revision.price | Price (INR) | True | True | Required only at submission | forms.py, models.py, services.py, tests.py, views.py |
| Revision.district | District | True | True | Required only at submission | forms.py, models.py, services.py, tests.py, views.py |
| Revision.locality | Town or locality | True | True | Required only at submission | forms.py, models.py, tests.py, views.py |
| Revision.state | State or union territory | True | True | Required only at submission | forms.py, models.py, services.py, tests.py, views.py |
| Revision.pickup_address | Private pickup address | False | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| Revision.pickup_landmark | Pickup landmark | False | True | Retain; structured or optional input | forms.py, models.py, views.py |
| Revision.map_taluka | Taluka | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| Revision.map_pin | PIN code | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| Revision.availability | Availability and pickup details | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py |
| Revision.delivery | Local delivery available | False | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| Revision.service_area | Delivery areas and lead time | False | False | Preserve historical value; hide from normal entry | models.py, services.py |
| Revision.delivery_districts | Delivery districts separated by commas | False | False | Preserve historical value; hide from normal entry | models.py, services.py |
| Revision.pickup_available | Pickup available | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| Revision.delivery_fee | Delivery fee (INR) | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| Revision.consent | I confirm ownership, accuracy and permission to publish the photos | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| Revision.seller_consent | seller consent | False | False | Preserve historical value; hide from normal entry | models.py, services.py |
| Revision.proposed_quantity | proposed quantity | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py |
| Revision.frozen_at | frozen at | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py |
| CowDetails.id | ID | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.revision | revision | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py, views.py |
| CowDetails.breed | Breed | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.animal | Female cow or heifer | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, tests.py |
| CowDetails.display_name | Cow name or reference | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.origin | Origin | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.weight | Approximate weight in kg | False | True | Retain; structured or optional input | forms.py, models.py |
| CowDetails.birth_date | Date of birth | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.age_months | Age in months | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.color | Colour and identifying marks | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py |
| CowDetails.tag | Private ear tag or ID | False | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.lactation | Lactation status | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, views.py |
| CowDetails.milk_yield | Daily milk yield (litres) | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.milk_pattern | Morning, evening and historical milk yields | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.lactation_stage | Lactation stage | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.yield_date | Yield observation date | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.milking_frequency | Milkings per day | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.lactation_number | Lactation number | False | True | Retain; structured or optional input | forms.py, models.py |
| CowDetails.calved_at | Last calving date | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.pregnancy | Pregnancy status | False | True | Retain; structured or optional input | forms.py, models.py |
| CowDetails.expected_calving | Expected calving date | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.calves | Previous calves | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.pregnancy_months | Months pregnant | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.reproduction | Breeding and calving history | False | True | Retain; structured or optional input | forms.py, models.py |
| CowDetails.health | Health, recent illness and special care | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.vaccinated | Vaccinated (seller declaration) | False | True | Retain; structured or optional input | forms.py, models.py |
| CowDetails.vaccination | Vaccination status or date | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.deworming | Deworming status or date | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.vet_exam | Last veterinary examination | False | True | Retain; structured or optional input | forms.py, models.py |
| CowDetails.feeding | Feeding, fodder and supplements | False | True | Retain; structured or optional input | forms.py, models.py |
| CowDetails.housing | Housing, maintenance and temperament | False | False | Preserve historical value; hide from normal entry | models.py |
| CowDetails.taluka | Taluka | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| CowDetails.pin | Pickup PIN code | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.purpose | Lawful sale purpose | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.reason | Reason for sale | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.negotiable | Price is negotiable | False | True | Retain; structured or optional input | forms.py, models.py |
| CowDetails.inspection | Inspection availability | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| CowDetails.transport | Pickup or transport arrangements | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, views.py |
| CowDetails.welfare | I acknowledge lawful sale and animal welfare requirements | False | False | Preserve historical value; hide from normal entry | models.py, views.py |
| DairyDetails.id | ID | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| DairyDetails.revision | revision | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py, views.py |
| DairyDetails.product_type | Product type | True | True | Retain; structured or optional input | forms.py, models.py, tests.py, views.py |
| DairyDetails.producer | Brand or producer | False | False | Preserve historical value; hide from normal entry | models.py, views.py |
| DairyDetails.milk_source | Cow milk source | False | False | Preserve historical value; hide from normal entry | models.py |
| DairyDetails.ingredients | Ingredients and allergens | False | False | Preserve historical value; hide from normal entry | models.py |
| DairyDetails.packaged | Packaged product | False | False | Preserve historical value; hide from normal entry | models.py |
| DairyDetails.unit | Unit | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py, views.py |
| DairyDetails.negotiable | Price is negotiable | False | False | Preserve historical value; hide from normal entry | forms.py, models.py |
| DairyDetails.packaging | Packaging information | False | False | Preserve historical value; hide from normal entry | models.py |
| DairyDetails.net_quantity | Net quantity | False | False | Preserve historical value; hide from normal entry | models.py |
| DairyDetails.min_order | Minimum order units | False | False | Preserve historical value; hide from normal entry | models.py, services.py |
| DairyDetails.max_order | Maximum order units | False | False | Preserve historical value; hide from normal entry | models.py, services.py |
| DairyDetails.batch | Batch or lot number | False | False | Preserve historical value; hide from normal entry | models.py, services.py |
| DairyDetails.manufactured | Packed or manufactured on | False | False | Preserve historical value; hide from normal entry | models.py |
| DairyDetails.expiry | Use-by or best-before date | True | True | Retain; structured or optional input | forms.py, models.py, services.py, tests.py |
| DairyDetails.storage | Storage and temperature | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| DairyDetails.licence | Private FSSAI number or applicability explanation | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| DairyDetails.licence_required | FSSAI documentation applies | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |
| DairyDetails.cold_chain | Cold chain or pickup conditions | False | False | Preserve historical value; hide from normal entry | models.py |
| DairyDetails.returns | Return or refund terms | False | False | Preserve historical value; hide from normal entry | models.py |
| EquipmentDetails.id | ID | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| EquipmentDetails.revision | revision | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py, views.py |
| EquipmentDetails.equipment_type | Equipment type | True | True | Retain; structured or optional input | forms.py, models.py, tests.py, views.py |
| EquipmentDetails.brand | Brand | False | True | Retain; structured or optional input | forms.py, models.py, tests.py, views.py |
| EquipmentDetails.model_name | Model | False | True | Retain; structured or optional input | forms.py, models.py, tests.py |
| EquipmentDetails.condition | Condition | True | True | Retain; structured or optional input | forms.py, models.py, tests.py, views.py |
| EquipmentDetails.year | Manufacture year | False | False | Preserve historical value; hide from normal entry | forms.py, models.py |
| EquipmentDetails.unit | Sale unit | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| EquipmentDetails.capacity | Capacity | False | False | Preserve historical value; hide from normal entry | models.py |
| EquipmentDetails.power | Power supply and voltage | False | False | Preserve historical value; hide from normal entry | models.py |
| EquipmentDetails.dimensions | Dimensions and weight | False | False | Preserve historical value; hide from normal entry | forms.py, models.py |
| EquipmentDetails.material | Material | False | False | Preserve historical value; hide from normal entry | models.py, tests.py |
| EquipmentDetails.compatibility | Compatibility and accessories | False | False | Preserve historical value; hide from normal entry | models.py |
| EquipmentDetails.serial | Private serial number | False | False | Preserve historical value; hide from normal entry | models.py, views.py |
| EquipmentDetails.warranty | Warranty and invoice availability | False | False | Preserve historical value; hide from normal entry | models.py |
| EquipmentDetails.defects | Known defects or none | False | False | Preserve historical value; hide from normal entry | models.py |
| EquipmentDetails.service | Installation and service terms | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py, views.py |
| EquipmentDetails.usage | Usage and maintenance history | False | False | Preserve historical value; hide from normal entry | models.py |
| EquipmentDetails.negotiable | Price is negotiable | False | False | Preserve historical value; hide from normal entry | forms.py, models.py |
| ListingImage.id | ID | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| ListingImage.angle | angle | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py |
| ListingImage.content_hash | content hash | False | False | Preserve historical value; hide from normal entry | models.py, services.py |
| ListingImage.revision | revision | False | False | Preserve historical value; hide from normal entry | models.py, services.py, tests.py, views.py |
| ListingImage.file | file | False | False | Preserve historical value; hide from normal entry | forms.py, models.py, services.py, tests.py, views.py |
| ListingImage.uploader | uploader | False | False | Preserve historical value; hide from normal entry | models.py, services.py |
| ListingImage.position | position | False | False | Preserve historical value; hide from normal entry | models.py, services.py, views.py |

## Findings

- Cow forms force exact age, colour, health prose, milk yield and reason while hiding lactation. Replace these with honest structured unknown/conditional choices.
- Draft saving runs submission forms and cannot save missing price/location. Introduce an owner-scoped JSON draft with private normalized photos; never create placeholder revisions.
- Dairy expiry conflates availability and safety. Add fresh-milk availability separate from expiry and inventory, with immutable order snapshots.
- Generic metadata presentation can expose newly added fields. Replace it with explicit public/private allowlists.
- The photo workflow preserves revisions but lacks legacy slot assignment, durable uploads on validation errors, category-specific product limits, and persistent cover identity.
- Location metadata should remain private, with profile-prefilled location and optional PIN/GPS.
- Keep legacy values/documents and old approvals unchanged. New submitted revisions use structured requirements.
