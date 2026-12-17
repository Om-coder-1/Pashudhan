import json
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from django.core.files.base import ContentFile
from django.core.mail import send_mail
from django.test import SimpleTestCase, override_settings
from django.core.exceptions import SuspiciousFileOperation
from botocore.exceptions import ClientError
from config.cloud_email import BrevoDeliveryError
from config.cloud_storage import SupabaseStorage

@override_settings(EMAIL_BACKEND='config.cloud_email.BrevoBackend', BREVO_API_KEY='fake-key', DEFAULT_FROM_EMAIL='Pashudhan <sender@example.test>')
class CloudEmailTests(SimpleTestCase):
    @patch('config.cloud_email.urlopen')
    def test_payload(self, req):
        req.return_value.__enter__.return_value.status=201
        self.assertEqual(send_mail('Verify','https://example.test/verify/token/',None,['student@example.test']),1)
        request=req.call_args.args[0]
        self.assertEqual(request.full_url,'https://api.brevo.com/v3/smtp/email')
        self.assertEqual(request.get_header('Api-key'),'fake-key')
        data=json.loads(request.data)
        self.assertEqual(data['sender']['email'],'sender@example.test')
        self.assertIn('/verify/token/',data['textContent'])
    @patch('config.cloud_email.urlopen')
    def test_failure(self, req):
        req.side_effect=HTTPError('https://api.brevo.com/v3/smtp/email',401,'unauthorized',{},None)
        with self.assertRaises(BrevoDeliveryError):
            send_mail('Verify','link',None,['student@example.test'])
        self.assertEqual(send_mail('Verify','link',None,['student@example.test'],fail_silently=True),0)

class CloudStorageTests(SimpleTestCase):
    def setUp(self):
        self.storage=SupabaseStorage(); self.storage.client=Mock()
    def test_storage(self):
        client=self.storage.client
        client.head_object.side_effect=ClientError({'Error':{'Code':'404'}},'HeadObject')
        key=self.storage.save('images/example.webp',ContentFile(b'fake-image'))
        self.assertEqual(client.put_object.call_args.kwargs['Body'],b'fake-image')
        body=Mock(); body.iter_chunks.return_value=[b'fake-',b'image']; client.get_object.return_value={'Body':body}
        with self.storage.open(key,'rb') as f: self.assertEqual(f.read(),b'fake-image')
        body.close.assert_called_once()
        self.storage.delete(key)
        client.delete_object.assert_called_once_with(Bucket=self.storage.bucket,Key=key)
    def test_private_access(self):
        with self.assertRaises(NotImplementedError): self.storage.url('private/seller.pdf')
        with self.assertRaises(SuspiciousFileOperation): self.storage.exists('../private.pdf')
    def test_drafts(self):
        self.storage.client.head_object.side_effect=ClientError({'Error':{'Code':'404'}},'HeadObject')
        self.storage.client.list_objects_v2.return_value={'Contents':[{'Key':'drafts/p.jpg'}]}
        self.assertTrue(self.storage.exists('drafts'))
        self.storage.client.get_paginator.return_value.paginate.return_value=[{'Contents':[{'Key':'drafts/p.jpg'}]}]
        self.assertEqual(self.storage.listdir('drafts'),([],['p.jpg']))
