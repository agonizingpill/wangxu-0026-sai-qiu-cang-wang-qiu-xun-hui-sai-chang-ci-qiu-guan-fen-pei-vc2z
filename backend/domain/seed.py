"""Install Bayline's practice tournament stock and synthetic drop-test records."""


def seed(conn):
    conn.execute(
        """
        INSERT INTO tournament_courts(code,venue,surface) VALUES
         ('BAY-01','湾线巡回赛一号场','hard'), ('BAY-02','湾线巡回赛二号场','hard'),
         ('BAY-03','湾线巡回赛沙地场','clay') ON CONFLICT(code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO ball_lots(code,surface,source_ref) VALUES
          ('BL-ROUND','hard','WAREHOUSE-A51'), ('BL-SOFT','hard','WAREHOUSE-A32'),
          ('BL-CLAY','clay','WAREHOUSE-C01') ON CONFLICT(code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO ball_cans(code,lot,factory_seal,category) VALUES
          ('CAN-101','BL-ROUND','F-101','match_stock'), ('CAN-102','BL-ROUND','F-102','match_stock'),
          ('CAN-103','BL-ROUND','F-103','match_stock'), ('CAN-104','BL-SOFT','F-104','match_stock'),
          ('CAN-105','BL-ROUND','F-105','match_stock')
        ON CONFLICT(code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO unopened_certificates(can_code,witness_ref,witnessed_at,intact,inspected_by) VALUES
          ('CAN-101','SEAL-101','2026-11-20T10:00:00+08:00',true,'operator'),
          ('CAN-102','SEAL-102','2026-11-20T10:02:00+08:00',true,'operator'),
          ('CAN-104','SEAL-104','2026-11-20T10:04:00+08:00',true,'operator')
        ON CONFLICT(can_code) DO NOTHING
        """
    )
    with conn.cursor() as cursor:
        for suffix, baseline in (("ROUND", 145.3), ("SOFT", 133.5)):
            for sample in range(1, 4):
                code = f"LAB-{suffix}-{sample}"
                cursor.execute(
                    """
                    INSERT INTO ball_cans(code,lot,factory_seal,category) VALUES(%s,%s,%s,'lab_sample')
                    ON CONFLICT(code) DO NOTHING
                    """, (code, f"BL-{suffix}", f"F-{code}"),
                )
                cursor.executemany(
                    """
                    INSERT INTO bounce_observations(sample_can,open_minutes,humidity_pct,rebound_cm,test_ref)
                    VALUES(%s,%s,%s,%s,%s) ON CONFLICT(sample_can,open_minutes,humidity_pct) DO NOTHING
                    """,
                    [
                        (code, age, rh, round(baseline - .035 * age - .018 * (rh - 50) + (sample - 2) * .16, 2),
                         f"{code}-{age}-{rh}")
                        for age in (15, 60, 120) for rh in (35, 55, 75)
                    ],
                )
