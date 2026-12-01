import sqlite3
import pandas as pd

DB_PATH = "data/promptedbaseball.db"

conn = sqlite3.connect(DB_PATH)
pitches = pd.read_sql("SELECT pitcher, pitch_type FROM pitches WHERE pitch_type IS NOT NULL", conn)

counts = pitches.groupby(["pitcher", "pitch_type"]).size().unstack(fill_value=0) #df 1 row per pitcher 1 col per pitch type
total = counts.sum(axis=1) #1 row per pitcher showing total pitches

usage = counts.div(total, axis=0).add_prefix("usage_") # add_prefix puts usage infront of every column name
usage["pitches_thrown"] = total #sets pitches thrown as total
order = pd.read_sql("SELECT game_pk, at_bat_number, pitch_number, inning_topbot, pitcher FROM pitches", conn)
order = order.sort_values(["game_pk", "at_bat_number", "pitch_number"])

starters = order.groupby(["game_pk", "inning_topbot"]).head(1)
games = order.groupby("pitcher")["game_pk"].nunique()
starts = starters.groupby("pitcher").size()

role = pd.DataFrame({"games": games, "starts": starts.reindex(games.index, fill_value=0)})
role["start_pct"] = role["starts"] / role["games"]
role["role"] = role["start_pct"].apply(lambda p: "starter" if p >= 0.5 else "reliever")

usage = usage.join(role)

main_pitches = ["FF", "SI", "FC", "SL", "ST", "CU", "KC", "CH", "FS"]

for pitch in main_pitches:
    usage["leans_" + pitch] = 0

cutoff_rows = []
for r in ["starter", "reliever"]:
    in_pool = (usage["role"] == r) & (usage["pitches_thrown"] >= 200)
    for pitch in main_pitches:
        col = "usage_" + pitch
        cutoff = usage[in_pool & (usage[col] > 0)][col].quantile(0.8)
        cutoff_rows.append({"role": r, "pitch": pitch, "cutoff": cutoff})
        usage.loc[in_pool & (usage[col] >= cutoff), "leans_" + pitch] = 1 #row before the comma, column after

pd.DataFrame(cutoff_rows).to_sql("pitch_cutoffs", conn, if_exists="replace", index=False)

arm = pd.read_sql("SELECT pitcher, arm_angle FROM pitches WHERE arm_angle IS NOT NULL", conn)
arm_stats = arm.groupby("pitcher")["arm_angle"].agg(["median", "count"])
arm_stats = arm_stats[arm_stats["count"] >= 30]
arm_stats["median"] = arm_stats["median"].round(1)
arm_bins = [-200, -40.05, 18.25, 30.55, 52.35, 200]
arm_labels = ["submarine", "sidearm", "low three-quarters", "three-quarters", "over the top"]
arm_stats["arm_slot"] = pd.cut(arm_stats["median"], bins=arm_bins, labels=arm_labels)

usage["median_arm_angle"] = arm_stats["median"]
usage["arm_slot"] = arm_stats["arm_slot"].astype(object)

usage = usage.reset_index() #turns pitcher_id from row name to just a regular column(numbers rows)

usage.to_sql("pitcher_profiles", conn, if_exists="replace", index=False)
conn.close()

print(f"built pitcher_profiles: {len(usage)} rows")