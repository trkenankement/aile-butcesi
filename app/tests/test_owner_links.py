"""Bağlı hedef ve varlıkların hesap sahipliği tutarlılığı."""
import unittest
from unittest import mock
import test_server
from test_server import db, access

class OwnerLinkTests(unittest.TestCase):
    setUp = test_server.TransactionApiTests.setUp
    tearDown = test_server.TransactionApiTests.tearDown
    call = lambda self, *args, **kwargs: test_server.PrivacyTests.call(self, *args, **kwargs)
    first_admin = test_server.MemberAdminTests.first_admin
    login = test_server.MemberAdminTests.login

    def setup_accounts(self):
        admin = self.first_admin()
        with db.database() as connection:
            for i, owner in ((11, 1), (12, 2), (13, None), (14, 1), (15, None)):
                connection.execute("INSERT INTO accounts (id,name,kind,owner_member_id,track_balance,opening_date) VALUES (?,?, 'banka',?,1,'2000-01-01')",(i,f"Hesap {i}",owner))
        return admin

    def goal(self, admin, owner, account, name="Hedef"):
        return self.call("POST","/api/goals",{"name":name,"member_id":owner,"account_id":account,"target_minor":1000},admin)

    def asset(self, admin, owner, account, name="Fon"):
        return self.call("POST","/api/assets",{"name":name,"owner_member_id":owner,"account_id":account,"asset_type":"fon"},admin)

    def test_goal_same_owner_and_shared_only(self):
        admin=self.setup_accounts()
        for owner, account in ((None,11),(1,12),(2,11),(1,13),(None,12)):
            with self.subTest(owner=owner,account=account):
                self.assertEqual(self.goal(admin,owner,account)[0],400)
        for owner,account in ((1,11),(2,12),(None,13),(1,None)):
            with self.subTest(owner=owner,account=account):
                status,body,_=self.goal(admin,owner,account,f"Hedef {account}")
                self.assertEqual(status,201,body)
        goal=self.goal(admin,1,14,"İkinci")[1]
        self.assertEqual(self.call("PUT",f"/api/goals/{goal['id']}",{"member_id":2},admin)[0],400)
        self.assertEqual(self.call("PUT",f"/api/goals/{goal['id']}",{"account_id":15},admin)[0],400)
        self.assertEqual(self.call("PUT","/api/accounts/14",{"owner_member_id":2},admin)[0],409)
        self.assertEqual(self.call("PUT",f"/api/goals/{goal['id']}",{"name":"Yeni hedef"},admin)[0],200)

    def test_asset_private_owner_and_explicit_shared_account(self):
        admin=self.setup_accounts()
        for owner,account in ((None,11),(1,12),(2,11)):
            self.assertEqual(self.asset(admin,owner,account)[0],400)
        for owner,account in ((1,11),(2,12),(None,13),(1,13),(2,None)):
            status,body,_=self.asset(admin,owner,account,f"Fon {owner} {account}")
            self.assertEqual(status,201,body)
        asset=self.asset(admin,1,14,"Diğer fon")[1]
        self.assertEqual(self.call("PUT",f"/api/assets/{asset['id']}",{"owner_member_id":2},admin)[0],400)
        self.assertEqual(self.call("PUT",f"/api/assets/{asset['id']}",{"owner_member_id":None},admin)[0],400)
        self.assertEqual(self.call("PUT","/api/accounts/14",{"owner_member_id":2},admin)[0],409)
        self.assertEqual(self.call("PUT","/api/accounts/13",{"owner_member_id":1},admin)[0],409)

    def test_existing_invalid_link_can_be_renamed_or_repaired_not_extended(self):
        admin=self.setup_accounts()
        with db.database() as conn:
            goal=conn.execute("INSERT INTO goals (name,member_id,account_id,target_minor) VALUES ('Eski hedef',2,11,1000)").lastrowid
            asset=conn.execute("INSERT INTO assets (name,asset_type,owner_member_id,account_id) VALUES ('Eski varlık','fon',2,11)").lastrowid
        self.assertEqual(self.call("PUT",f"/api/goals/{goal}",{"name":"Eski hedef düzenlendi"},admin)[0],200)
        self.assertEqual(self.call("PUT",f"/api/assets/{asset}",{"name":"Eski varlık düzenlendi"},admin)[0],200)
        self.assertEqual(self.call("PUT",f"/api/goals/{goal}",{"account_id":14},admin)[0],400)
        self.assertEqual(self.call("PUT",f"/api/assets/{asset}",{"account_id":14},admin)[0],400)
        self.assertEqual(self.call("PUT",f"/api/goals/{goal}",{"account_id":12},admin)[0],200)
        self.assertEqual(self.call("PUT",f"/api/assets/{asset}",{"account_id":12},admin)[0],200)

    def test_normal_member_cannot_use_other_private_account(self):
        admin=self.setup_accounts()
        self.assertEqual(self.call("PUT","/api/members/2",{"role_id":3},admin)[0],200)
        status,_,mert=self.login(2,new_pin="123456")
        self.assertEqual(status,200)
        self.assertEqual(self.goal(mert,2,11)[0],403)
        self.assertEqual(self.asset(mert,2,11)[0],403)
        self.assertEqual(self.goal(mert,2,12)[0],201)
        self.assertEqual(self.asset(mert,2,12)[0],201)
