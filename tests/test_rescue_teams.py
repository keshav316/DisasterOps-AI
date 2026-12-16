from uuid import uuid4

from fastapi.testclient import TestClient

from tests.conftest import CITIZEN, link_token, login, provision, register


def test_rescue_team_lifecycle_and_priority_ordering(app, engine, outbox):
    provision(engine, "disp_team", "dispatcher")
    provision(engine, "resp_alpha", "responder")
    provision(engine, "resp_beta", "responder")

    with TestClient(app, base_url="https://testserver") as citizen_client:
        register(citizen_client, outbox)
        login(citizen_client, CITIZEN)
        r1 = citizen_client.post(
            "/api/v1/citizen/sos",
            json={
                "request_id": str(uuid4()),
                "latitude": 28.6139,
                "longitude": 77.2090,
                "message": "Lower priority case",
            },
        )
        assert r1.status_code == 201
        report1_id = r1.json()["report_id"]

        r2 = citizen_client.post(
            "/api/v1/citizen/sos",
            json={
                "request_id": str(uuid4()),
                "latitude": 28.6505,
                "longitude": 77.2300,
                "message": "Critical rescue first case",
            },
        )
        assert r2.status_code == 201
        report2_id = r2.json()["report_id"]

        # Citizen cannot access rescue teams
        assert citizen_client.get("/api/v1/rescue/teams").status_code == 403
        assert (
            citizen_client.post(
                "/api/v1/rescue/teams",
                json={"name": "Unauthorized Team", "unit_type": "BOAT"},
            ).status_code
            == 403
        )

    with TestClient(app, base_url="https://testserver") as disp_client:
        login(disp_client, "disp_team")

        # Create a rescue team with resp_alpha
        team_res = disp_client.post(
            "/api/v1/rescue/teams",
            json={
                "name": "Alpha Boat Unit",
                "unit_type": "BOAT",
                "member_usernames": ["resp_alpha"],
            },
        )
        assert team_res.status_code == 201
        team = team_res.json()
        assert team["name"] == "Alpha Boat Unit"
        assert team["members"] == ["resp_alpha"]
        assert team["status"] == "AVAILABLE"

        # Update team status
        patch_res = disp_client.patch(
            f"/api/v1/rescue/teams/{team['id']}",
            json={"status": "DEPLOYED"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["status"] == "DEPLOYED"

        # Open incidents for both reports
        inc1 = disp_client.post(
            "/api/v1/rescue/incidents", json={"report_id": report1_id}
        ).json()["id"]
        inc2 = disp_client.post(
            "/api/v1/rescue/incidents", json={"report_id": report2_id}
        ).json()["id"]

        # Assign inc1 with priority 3, inc2 with priority 1 (Rescue First)
        a1 = disp_client.post(
            f"/api/v1/rescue/incidents/{inc1}/assignments",
            json={"team_id": team["id"], "priority_rank": 3},
        )
        assert a1.status_code == 201
        assert a1.json()["priority_rank"] == 3

        a2 = disp_client.post(
            f"/api/v1/rescue/incidents/{inc2}/assignments",
            json={"team_id": team["id"], "priority_rank": 1},
        )
        assert a2.status_code == 201
        assert a2.json()["priority_rank"] == 1

    # Team member resp_alpha sees priority 1 FIRST
    with TestClient(app, base_url="https://testserver") as resp_client:
        login(resp_client, "resp_alpha")
        # Responder cannot create teams
        assert (
            resp_client.post(
                "/api/v1/rescue/teams",
                json={"name": "Rogue Team", "unit_type": "GENERAL"},
            ).status_code
            == 403
        )
        queue = resp_client.get("/api/v1/rescue/assignments")
        assert queue.status_code == 200
        items = queue.json()
        assert len(items) == 2
        assert items[0]["priority_rank"] == 1
        assert items[0]["report"]["id"] == report2_id
        assert items[1]["priority_rank"] == 3
        assert items[1]["report"]["id"] == report1_id

        # Confirm top-priority assignment
        conf = resp_client.post(
            f"/api/v1/rescue/assignments/{items[0]['id']}/confirm"
        )
        assert conf.status_code == 200
        assert conf.json()["status"] == "CONFIRMED"

    # Non-member resp_beta cannot see or confirm Alpha Boat Unit's assignments
    with TestClient(app, base_url="https://testserver") as other_resp:
        login(other_resp, "resp_beta")
        assert other_resp.get("/api/v1/rescue/assignments").json() == []
        assert (
            other_resp.post(
                f"/api/v1/rescue/assignments/{a1.json()['id']}/confirm"
            ).status_code
            == 404
        )

    # Dispatcher re-prioritizes a1 to #1
    with TestClient(app, base_url="https://testserver") as disp_client:
        login(disp_client, "disp_team")
        re_prio = disp_client.patch(
            f"/api/v1/rescue/assignments/{a1.json()['id']}/priority",
            json={"priority_rank": 1},
        )
        assert re_prio.status_code == 200
        assert re_prio.json()["priority_rank"] == 1


def test_create_team_with_login_credentials(app, engine):
    provision(engine, "disp_creds", "dispatcher")

    with TestClient(app, base_url="https://testserver") as disp_client:
        login(disp_client, "disp_creds")
        res = disp_client.post(
            "/api/v1/rescue/teams",
            json={
                "name": "Panda",
                "unit_type": "GENERAL",
                "team_username": "panda123",
                "team_password": "synthetic team password 123",
            },
        )
        assert res.status_code == 201
        data = res.json()
        assert data["name"] == "Panda"
        assert data["members"] == ["panda123"]

        # Duplicate username is rejected
        dup = disp_client.post(
            "/api/v1/rescue/teams",
            json={
                "name": "Panda Two",
                "unit_type": "BOAT",
                "team_username": "panda123",
                "team_password": "synthetic team password 123",
            },
        )
        assert dup.status_code == 409

    # New team account can sign in immediately as a responder
    with TestClient(app, base_url="https://testserver") as team_client:
        login_res = team_client.post(
            "/api/v1/auth/login",
            json={
                "username": "panda123",
                "password": "synthetic team password 123",
            },
        )
        assert login_res.status_code == 204
        me = team_client.get("/api/v1/auth/me")
        assert me.status_code == 200
        assert me.json()["role"] == "responder"
        assert me.json()["username"] == "panda123"


def test_team_first_login_email_and_assignment_distance(app, engine, outbox):
    provision(engine, "disp_loc", "dispatcher")

    # Citizen submits SOS at Connaught Place, New Delhi (28.6315, 77.2167)
    with TestClient(app, base_url="https://testserver") as citizen_client:
        register(citizen_client, outbox)
        login(citizen_client, CITIZEN)
        sos = citizen_client.post(
            "/api/v1/citizen/sos",
            json={
                "request_id": str(uuid4()),
                "latitude": 28.6315,
                "longitude": 77.2167,
                "message": "Need rescue near Connaught Place",
            },
        )
        assert sos.status_code == 201
        report_id = sos.json()["report_id"]

    # Dispatcher creates team with email and assigns incident
    with TestClient(app, base_url="https://testserver") as disp_client:
        login(disp_client, "disp_loc")
        team = disp_client.post(
            "/api/v1/rescue/teams",
            json={
                "name": "Blue Team One",
                "unit_type": "AMBULANCE",
                "team_email": "blueteam@example.com",
                "team_username": "blueteam1",
                "team_password": "synthetic team password 123",
            },
        ).json()
        inc_id = disp_client.post(
            "/api/v1/rescue/incidents", json={"report_id": report_id}
        ).json()["id"]
        disp_client.post(
            f"/api/v1/rescue/incidents/{inc_id}/assignments",
            json={"team_id": team["id"], "priority_rank": 1},
        )

    sent_before = len(outbox)

    # First login of blueteam1 sends live-location email to team_email
    with TestClient(app, base_url="https://testserver") as team_client:
        res = team_client.post(
            "/api/v1/auth/login",
            json={
                "username": "blueteam1",
                "password": "synthetic team password 123",
            },
        )
        assert res.status_code == 204
        assert len(outbox) == sent_before + 1
        assert outbox[-1]["to"] == "blueteam@example.com"
        token = link_token(outbox[-1])

        # Second login does NOT re-send automatically
        team_client.post(
            "/api/v1/auth/login",
            json={
                "username": "blueteam1",
                "password": "synthetic team password 123",
            },
        )
        assert len(outbox) == sent_before + 1

        # Team opens link and shares GPS position (India Gate: 28.6129, 77.2295)
        acc = team_client.post(
            "/api/v1/live/accept", json={"token": token, "share": True}
        )
        assert acc.status_code == 200
        pos = team_client.post(
            "/api/v1/live/position",
            json={"latitude": 28.6129, "longitude": 77.2295, "accuracy_meters": 10},
        )
        assert pos.status_code == 204

        # Team's assignments now include distance_km (~2.42 km) and team coordinates
        assignments = team_client.get("/api/v1/rescue/assignments").json()
        assert len(assignments) == 1
        assert assignments[0]["team_latitude"] == 28.6129
        assert assignments[0]["team_longitude"] == 77.2295
        assert 2.0 <= assignments[0]["distance_km"] <= 3.0

        locs = team_client.get("/api/v1/rescue/teams/locations").json()
        assert len(locs) == 1
        assert locs[0]["status"] == "LIVE"
        assert locs[0]["latitude"] == 28.6129


def test_headquarter_dispatcher_email_login(app, engine):
    from tests.conftest import PASSWORD

    provision(engine, "hq_admin", "dispatcher")

    with TestClient(app, base_url="https://testserver") as client:
        login(client, "hq_admin")
        save = client.put(
            "/api/v1/rescue/account/email", json={"email": "hq@example.com"}
        )
        assert save.status_code == 200
        assert save.json()["email"] == "hq@example.com"
        me = client.get("/api/v1/auth/me").json()
        assert me["username"] == "hq_admin"
        assert me["email"] == "hq@example.com"
        client.post("/api/v1/auth/logout")

        # Sign back in using the HQ email instead of username
        email_login = client.post(
            "/api/v1/auth/login",
            json={"email": "hq@example.com", "password": PASSWORD},
        )
        assert email_login.status_code == 204
        me_after = client.get("/api/v1/auth/me").json()
        assert me_after["role"] == "dispatcher"
        assert me_after["email"] == "hq@example.com"


def test_rescue_organization_signup_isolation_and_team_email_login(app, engine, outbox):
    from tests.conftest import PASSWORD

    with TestClient(app, base_url="https://testserver") as client:
        page = client.get("/rescue-register")
        assert page.status_code == 200

        # Company A registers via /auth/register-rescue
        reg = client.post(
            "/api/v1/auth/register-rescue",
            json={
                "organization_name": "MedRescue Corp",
                "org_type": "PRIVATE_MEDICAL",
                "email": "medrescue@example.com",
                "username": "medrescue_hq",
                "password": PASSWORD,
            },
        )
        assert reg.status_code == 202
        token = link_token(outbox[-1])

        inspect_res = client.post("/api/v1/live/inspect", json={"token": token})
        assert inspect_res.status_code == 200
        assert inspect_res.json()["purpose"] == "org_signup"

        acc = client.post(
            "/api/v1/live/accept",
            json={"token": token, "password": PASSWORD, "share": False},
        )
        assert acc.status_code == 200
        assert acc.json()["status"] == "verified"

        # Log in to Company A HQ via email
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "medrescue@example.com", "password": PASSWORD},
        )
        assert login_res.status_code == 204
        me = client.get("/api/v1/auth/me").json()
        assert me["role"] == "dispatcher"
        assert me["organization"]["name"] == "MedRescue Corp"

        # Company A creates a team with email + username + password
        team_res = client.post(
            "/api/v1/rescue/teams",
            json={
                "name": "MedRescue Unit 1",
                "unit_type": "AMBULANCE",
                "team_email": "unit1@medrescue.example.com",
                "team_username": "med_unit_1",
                "team_password": "synthetic unit password 123",
            },
        )
        assert team_res.status_code == 201
        team_id = team_res.json()["id"]
        client.post("/api/v1/auth/logout")

    # Company B cannot view or modify Company A's teams
    provision(engine, "other_org_hq", "dispatcher")
    with TestClient(app, base_url="https://testserver") as client_b:
        # Simulate another organization owner
        reg_b = client_b.post(
            "/api/v1/auth/register-rescue",
            json={
                "organization_name": "CityRelief NGO",
                "org_type": "NGO",
                "email": "cityrelief@example.com",
                "username": "cityrelief_hq",
                "password": PASSWORD,
            },
        )
        assert reg_b.status_code == 202
        tok_b = link_token(outbox[-1])
        client_b.post(
            "/api/v1/live/accept",
            json={"token": tok_b, "password": PASSWORD, "share": False},
        )
        client_b.post(
            "/api/v1/auth/login",
            json={"email": "cityrelief@example.com", "password": PASSWORD},
        )
        assert client_b.get("/api/v1/rescue/teams").json() == []
        assert (
            client_b.patch(
                f"/api/v1/rescue/teams/{team_id}", json={"status": "OFF_DUTY"}
            ).status_code
            == 404
        )

    # MedRescue Unit 1 logs in via email, updates its email, and logs in with new email
    with TestClient(app, base_url="https://testserver") as unit_client:
        u_login = unit_client.post(
            "/api/v1/auth/login",
            json={
                "email": "unit1@medrescue.example.com",
                "password": "synthetic unit password 123",
            },
        )
        assert u_login.status_code == 204
        upd = unit_client.put(
            "/api/v1/rescue/team/email",
            json={"email": "unit1_new@medrescue.example.com"},
        )
        assert upd.status_code == 200
        unit_client.post("/api/v1/auth/logout")

        relogin = unit_client.post(
            "/api/v1/auth/login",
            json={
                "email": "unit1_new@medrescue.example.com",
                "password": "synthetic unit password 123",
            },
        )
        assert relogin.status_code == 204
