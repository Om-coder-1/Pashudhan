"""Run with manage.py test market.test_listing_browser after installing requirements-dev."""
import importlib.util
from pathlib import Path
import os
from tempfile import TemporaryDirectory
from unittest import skipUnless
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings, tag
from accounts.tests import account
from .tests import sign_as, picture


@tag("browser")
@skipUnless(importlib.util.find_spec("playwright"), "Install requirements-dev.txt for browser tests")
class ListingBrowserTests(StaticLiveServerTestCase):
    def test_wizard_mobile_languages_photos_and_submission(self):
        from playwright.sync_api import sync_playwright
        seller=account('browser-wizard@example.test')
        client=sign_as(seller,True)
        with TemporaryDirectory() as directory, override_settings(MEDIA_ROOT=directory), sync_playwright() as driver:
            browser=driver.chromium.launch(**({"executable_path": os.environ["PLAYWRIGHT_CHROMIUM_EXECUTABLE"]} if os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE") else {}))
            context=browser.new_context()
            context.add_cookies([{'name':'sessionid','value':client.cookies['sessionid'].value,'url':self.live_server_url}])
            page=context.new_page()
            errors=[]
            def choose(name,value):
                field=page.locator(f'select[name="{name}"]')
                if field.count(): field.select_option(value)
                else: page.locator(f'[name="{name}"][value="{value}"]').check()
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.on('console',lambda message:errors.append(message.text) if message.type=='error' else None)
            for language in ('en','hi','mr'):
                context.add_cookies([{'name':'pashu_language','value':language,'url':self.live_server_url}])
                for width in (320,360,390,412,1280):
                    page.set_viewport_size({'width':width,'height':900})
                    page.goto(self.live_server_url+'/seller/listings/new/cow/')
                    page.locator('[data-next]').click()
                    self.assertTrue(page.locator('[data-step-panel="1"]').is_visible())
                    page.locator('[data-back]').click()
                    self.assertFalse(page.evaluate('document.documentElement.scrollWidth > innerWidth'),f'Overflow: {language}/{width}')
            context.add_cookies([{'name':'pashu_language','value':'en','url':self.live_server_url}])
            page.goto(self.live_server_url+'/seller/listings/new/cow/')
            choose("animal", "COW")
            choose("breed", "Gir")
            choose("age_range", "4TO6")
            choose("lactation", "DRY")
            self.assertFalse(page.locator('[data-question="milk_yield"]').is_visible())
            choose("health_status", "NONE")
            page.locator('[data-next]').click()
            for angle,color in zip(('FRONT','LEFT','RIGHT','REAR'),('red','blue','green','yellow')):
                file=picture(color)
                page.locator('[name="photo_'+angle+'"]').set_input_files({'name':file.name,'mimeType':'image/png','buffer':file.read()})
            page.get_by_text('All 4 required photos added',exact=True).wait_for()
            page.locator('[data-next]').click()
            page.locator('[name="price"]').fill('50000')
            if not page.locator('[data-location-fields]').evaluate('element => element.open'):
                page.locator('[data-location-fields] summary').click()
            page.locator('[name="state"]').select_option('Maharashtra')
            page.locator('[name="district"]').fill('Pune')
            page.locator('[name="locality"]').fill('Baramati')
            page.locator('[data-next]').click()
            page.locator('[name="consent"]').check()
            page.locator('button[name="preview"]').click()
            page.locator('.listing-preview').wait_for()
            self.assertIn('Gir',page.locator('.listing-preview').inner_text())
            output=Path('.qa');output.mkdir(exist_ok=True)
            page.screenshot(path=str(output/'cow-preview.png'),full_page=True)
            page.locator('button[name="submit"]').click()
            page.wait_for_url('**/seller/listings/*/')
            self.assertIn('sent for review',page.locator('body').inner_text())
            for category in ('dairy','equipment'):
                page.goto(self.live_server_url+'/seller/listings/new/'+category+'/')
                if category=='dairy':
                    choose("product_code", "MILK")
                    choose("packaged", "False")
                else:
                    choose("equipment_code", "TOOLS")
                if category=='dairy':
                    from django.utils import timezone
                    page.locator('[name="unit"]').select_option('L')
                    page.locator('[name="net_quantity"]').fill('1')
                    choose("availability_session", "MORNING")
                    page.locator('[name="collection_date"]').fill(timezone.localdate().isoformat())
                    choose("treatment", "RAW")
                else:
                    choose("condition", "USED")
                    choose("working_status", "WORKING")
                    choose("damage_status", "NONE")
                page.locator('[data-next]').click()
                file=picture('purple')
                page.locator('[name="photos"]').set_input_files({'name':file.name,'mimeType':'image/png','buffer':file.read()})
                page.locator('[data-next]').click()
                page.locator('[name="price"]').fill('60' if category=='dairy' else '500')
                page.locator('[name="quantity"]').fill('10' if category=='dairy' else '1')
                if not page.locator('[data-location-fields]').evaluate('element => element.open'):
                    page.locator('[data-location-fields] summary').click()
                page.locator('[name="state"]').select_option('Maharashtra')
                page.locator('[name="district"]').fill('Pune')
                page.locator('[name="locality"]').fill('Baramati')
                page.locator('[data-next]').click()
                page.locator('[name="consent"]').check()
                page.locator('button[name="preview"]').click()
                page.locator('.listing-preview').wait_for()
                page.set_viewport_size({'width':360,'height':900})
                self.assertFalse(page.evaluate('document.documentElement.scrollWidth > innerWidth'))
                page.screenshot(path=str(output/(category+'-preview.png')),full_page=True)
                page.locator('button[name="submit"]').click()
                page.wait_for_url('**/seller/listings/*/')
            self.assertEqual(errors,[])
            browser.close()
