"""Install Bayline's practice tournament stock and synthetic drop-test records."""


def seed(conn):
    conn.execute(
        """
        INSERT INTO tournament_courts(code,venue,surface) VALUES
         ('BAY-01','湾线巡回赛一号场','hard'), ('BAY-02','湾线巡回赛二号场','hard'),
         ('BAY-03','湾线巡回赛沙地场','clay'),
         ('BAY-09','下一站湾线教学场','hard') ON CONFLICT(code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO ball_lots(code,surface,source_ref) VALUES
          ('BL-ROUND','hard','WAREHOUSE-A51'), ('BL-SOFT','hard','WAREHOUSE-A32'),
          ('BL-CLAY','clay','WAREHOUSE-C01'),
          ('BL-NEXT-A','hard','ONHAND-A91'), ('BL-NEXT-B','hard','ONHAND-A92'),
          ('BL-NEXT-C','hard','NEIGHBOUR-C77') ON CONFLICT(code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO ball_cans(code,lot,factory_seal,category) VALUES
          ('CAN-101','BL-ROUND','F-101','match_stock'), ('CAN-102','BL-ROUND','F-102','match_stock'),
          ('CAN-103','BL-ROUND','F-103','match_stock'), ('CAN-104','BL-SOFT','F-104','match_stock'),
          ('CAN-105','BL-ROUND','F-105','match_stock'),
          ('CAN-201','BL-NEXT-A','F-201','match_stock'), ('CAN-202','BL-NEXT-A','F-202','match_stock'),
          ('CAN-203','BL-NEXT-B','F-203','match_stock')
        ON CONFLICT(code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO unopened_certificates(can_code,witness_ref,witnessed_at,intact,inspected_by) VALUES
          ('CAN-101','SEAL-101','2026-11-20T10:00:00+08:00',true,'operator'),
          ('CAN-102','SEAL-102','2026-11-20T10:02:00+08:00',true,'operator'),
          ('CAN-104','SEAL-104','2026-11-20T10:04:00+08:00',true,'operator'),
          ('CAN-201','SEAL-201','2026-12-08T16:40:00+08:00',true,'operator'),
          ('CAN-202','SEAL-202','2026-12-08T16:42:00+08:00',true,'operator'),
          ('CAN-203','SEAL-203','2026-12-08T16:44:00+08:00',true,'operator')
        ON CONFLICT(can_code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO tournament_matches(code,court,warmup_at,closes_at,planned_open_minutes,humidity_pct,sets)
        SELECT 'MATCH-NEXT','BAY-09','2026-12-09T09:00:00+08:00','2026-12-09T12:30:00+08:00',
               60,55,3
        WHERE NOT EXISTS (SELECT 1 FROM tournament_matches WHERE code='MATCH-NEXT')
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
        # Next-station retained cans: six per lot, nine readings each (162 per lot).
        # BL-NEXT-A passes all six; BL-NEXT-B has one genuinely soft can (5-of-6 holds);
        # BL-NEXT-C is the neighbour-station lot and also passes, but is not on hand.
        for lot_code, baseline, shifts, tag in (
            ("BL-NEXT-A", 143.6, (-1.0, -0.6, -0.2, 0.2, 0.6, 1.0), "NXA"),
            ("BL-NEXT-B", 141.4, (-7.5, -0.7, -0.3, 0.1, 0.5, 0.9), "NXB"),
            ("BL-NEXT-C", 143.2, (-0.9, -0.5, -0.1, 0.3, 0.7, 1.1), "NXC"),
        ):
            for sample, shift in enumerate(shifts, start=1):
                code = f"LAB-{tag}-{sample}"
                cursor.execute(
                    """
                    INSERT INTO ball_cans(code,lot,factory_seal,category) VALUES(%s,%s,%s,'lab_sample')
                    ON CONFLICT(code) DO NOTHING
                    """, (code, lot_code, f"F-{code}"),
                )
                cursor.executemany(
                    """
                    INSERT INTO bounce_observations(sample_can,open_minutes,humidity_pct,rebound_cm,test_ref)
                    VALUES(%s,%s,%s,%s,%s) ON CONFLICT(sample_can,open_minutes,humidity_pct) DO NOTHING
                    """,
                    [
                        (code, age, rh,
                         round(baseline + shift - .035 * age - .018 * (rh - 50) + ((sample - 3.5) * .05), 2),
                         f"{code}-{age}-{rh}")
                        for age in (15, 60, 120) for rh in (35, 55, 75)
                    ],
                )
