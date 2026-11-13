"""Business-role boundaries cover every route and uploaded-file owner."""
from datetime import date
from io import StringIO
from tempfile import TemporaryDirectory
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from circuits_profiling.models import CorporateCircuit, TransportCircuit, CircuitTicket, CircuitAttachment, CircuitTicketAttachment, CircuitRelatedLink
from core.modules import BUSINESS_ROLE_NAMES, business_roles, module_permissions


class BusinessRoleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('setup_module_roles', stdout=StringIO())
        User = get_user_model()
        cls.users = {}
        for index, name in enumerate(BUSINESS_ROLE_NAMES):
            user = User.objects.create_user(username=f'business-{index}')
            user.groups.add(Group.objects.get(name=name))
            cls.users[name] = user
        cls.corporate = CorporateCircuit.objects.create(company_name='Visible Corporate Office', circuit_id='CORP-PRIVATE', activation_date=date(2026,10,20))
        cls.transport = TransportCircuit.objects.create(company_name='Secret Transport Backbone', circuit_id='TRANS-PRIVATE', activation_date=date(2026,10,20))
        cls.corp_ticket = CircuitTicket.objects.create(content_object=cls.corporate, ticket_number='CORP-TICKET', description='Corporate ticket details')
        cls.transport_ticket = CircuitTicket.objects.create(content_object=cls.transport, ticket_number='SECRET-TRANSPORT-TICKET', description='Secret Transport ticket details')
        CircuitRelatedLink.objects.create(source=cls.corporate, target=cls.transport)

    def setUp(self):
        self.web = Client()
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        override = override_settings(MEDIA_ROOT=self.tmp.name, STORAGES={'default':{'BACKEND':'django.core.files.storage.FileSystemStorage'},'staticfiles':{'BACKEND':'django.contrib.staticfiles.storage.StaticFilesStorage'}})
        override.enable()
        self.addCleanup(override.disable)

    def url(self, name, kind='corporate', circuit=None, extra=()):
        circuit = circuit or (self.corporate if kind == 'corporate' else self.transport)
        return reverse('circuits_profiling:'+name, args=[kind,circuit.pk,*extra])

    def test_setup_creates_only_three_roles_without_assigning_users(self):
        self.assertEqual(set(Group.objects.values_list('name',flat=True)), set(BUSINESS_ROLE_NAMES))
        before = {u.pk:set(u.groups.values_list('pk',flat=True)) for u in self.users.values()}
        call_command('setup_module_roles',stdout=StringIO())
        self.assertEqual(Group.objects.count(),3)
        for user in self.users.values():
            self.assertEqual(before[user.pk],set(user.groups.values_list('pk',flat=True)))
        for name, required in business_roles():
            actual={p.content_type.app_label+'.'+p.codename for p in Group.objects.get(name=name).permissions.select_related('content_type')}
            self.assertEqual(required,actual)

    def test_sync_changes_only_business_grants_and_preserves_memberships(self):
        extra = Permission.objects.get(content_type__app_label='circuits_profiling',codename='change_corporatecircuit')
        group = Group.objects.get(name='Corporate view only')
        group.permissions.add(extra)
        legacy = Group.objects.create(name='Existing custom team')
        self.users['Corporate view only'].groups.add(legacy)
        call_command('setup_module_roles',stdout=StringIO(),stderr=StringIO())
        self.assertTrue(group.permissions.filter(pk=extra.pk).exists())
        call_command('setup_module_roles',sync=True,stdout=StringIO())
        self.assertFalse(group.permissions.filter(pk=extra.pk).exists())
        self.assertTrue(self.users['Corporate view only'].groups.filter(pk=legacy.pk).exists())

    def test_corporate_role_sees_one_module_and_no_transport_data(self):
        self.web.force_login(self.users['Corporate view only'])
        portal=self.web.get('/')
        self.assertEqual(len(portal.context['visible_modules']),1)
        self.assertTrue(portal.context['visible_modules'][0]['view_only'])
        listing=self.web.get('/circuits/')
        self.assertContains(listing,self.corporate.company_name)
        self.assertNotContains(listing,'?type=transport')
        detail=self.web.get(self.url('circuit_detail'))
        self.assertEqual(detail.status_code,200)
        self.assertNotContains(detail,self.transport.company_name)
        self.assertNotContains(detail,'cd-related-card')
        for route in ['/records/','/schedule/','/inventory/','/circuits/?type=transport',self.url('circuit_detail','transport'),self.url('circuit_ticket_detail','transport',extra=(self.transport_ticket.pk,))]:
            with self.subTest(route=route):self.assertEqual(self.web.get(route).status_code,403)
        self.assertEqual(self.web.get(reverse('circuits_profiling:related_circuit_search',args=['corporate'])).status_code,403)

    def test_ticket_lists_and_search_are_restricted_by_circuit_type(self):
        self.web.force_login(self.users['Corporate view only'])
        for suffix in ['', '?search=SECRET', '?status=open']:
            response=self.web.get('/circuits/tickets/'+suffix)
            self.assertEqual(response.status_code,200)
            self.assertNotContains(response,self.transport_ticket.ticket_number)
            self.assertNotContains(response,self.transport.company_name)
        self.assertContains(self.web.get('/circuits/tickets/'),self.corp_ticket.ticket_number)
        self.assertEqual(self.web.get(self.url('circuit_ticket_detail',extra=(self.corp_ticket.pk,))).status_code,200)

    def test_direct_uploads_check_parent_type_for_circuits_and_tickets(self):
        self.web.force_login(self.users['Corporate view only'])
        for parent, expected in [(self.corporate,200),(self.transport,403)]:
            file=CircuitAttachment.objects.create(content_object=parent,file=SimpleUploadedFile(f'{parent._meta.model_name}.txt',b'owner protected'))
            ticket=self.corp_ticket if expected==200 else self.transport_ticket
            ticket_file=CircuitTicketAttachment.objects.create(ticket=ticket,file=SimpleUploadedFile(f'{ticket.pk}.txt',b'ticket owner protected'))
            for url in [file.file.url,ticket_file.file.url]:
                response=self.web.get(url)
                self.assertEqual(response.status_code,expected)
                response.close()

    def test_read_only_roles_cannot_mutate_circuits_or_other_modules(self):
        for name in ['Corporate view only','TSR view']:
            self.web.force_login(self.users[name])
            for route in [self.url('circuit_field_update'),self.url('circuit_toggle_status'),'/circuits/import/','/circuits/tickets/add/','/records/requests/']:
                with self.subTest(role=name,route=route):self.assertEqual(self.web.post(route,{'field':'remarks','value':'blocked'}).status_code,403)
        self.corporate.refresh_from_db()
        self.assertNotEqual(self.corporate.remarks,'blocked')

    def test_tsr_views_all_systems_and_edits_without_delete_or_user_admin(self):
        for name in ['TSR','TSR view']:
            self.web.force_login(self.users[name])
            self.assertEqual(len(self.web.get('/').context['visible_modules']),6)
            for url in ['/records/','/schedule/','/inventory/','/circuits/','/circuits/?type=transport','/templates/list/','/ticketing/']:
                self.assertEqual(self.web.get(url).status_code,200)
        user=self.users['TSR']
        self.assertFalse(any('.delete_' in p or p.startswith('auth.') for p in user.get_all_permissions()))
        self.web.force_login(user)
        response=self.web.post(self.url('circuit_field_update'),{'field':'remarks','value':'TSR update'})
        self.assertEqual(response.status_code,200)
        self.corporate.refresh_from_db()
        self.assertEqual(self.corporate.remarks,'TSR update')
        self.assertEqual(self.web.post(self.url('circuit_delete')).status_code,403)
