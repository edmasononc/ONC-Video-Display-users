import os
import glob
import subprocess
import concurrent.futures
import imageio_ffmpeg
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from onc import ONC

# 1. TIME CALCULATIONS & LOGGING SETUP
local_tz = ZoneInfo("America/Vancouver")

def log_message(message):
    """Appends a timestamped message to the plain text diagnostic log."""
    log_file = "web_display/00_diagnosticLog.txt" 
    current_time = datetime.now(local_tz).strftime("%Y-%m-%d %I:%M %p")
    log_entry = f"[{current_time}] {message}\n"
    
    print(log_entry.strip()) # Print to the hidden console
    
    os.makedirs("web_display", exist_ok=True)
    try:
        with open(log_file, "a") as f:
            f.write(log_entry)
    except Exception as e:
        print(f"Could not write to log file: {e}")

# Start the daily log trail
log_message("--------------------------------------------------")
log_message("STARTING DAILY VIDEO UPDATE PROCESS")

# 2. CONNECT TO ONC
try:
    log_message("Step 1: Connecting to ONC API...")
    onc = ONC("YOUR_TOKEN_HERE", outPath="web_display")
except Exception as e:
    log_message(f"ERROR: Could not connect to ONC API. Details: {e}. Please email Edward if this persists.")
    exit()

# 3. DATE SETUP (Previous Local Day)
now_local = datetime.now(local_tz)
yesterday_local = now_local - timedelta(days=1)

start_of_yesterday = yesterday_local.replace(hour=0, minute=0, second=0, microsecond=0)
end_of_yesterday = start_of_yesterday + timedelta(days=1) - timedelta(seconds=1)

start_utc = start_of_yesterday.astimezone(timezone.utc)
end_utc = end_of_yesterday.astimezone(timezone.utc)

date_from_str = start_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
date_to_str = end_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z")
date_label = start_of_yesterday.strftime("%Y%m%d")

lCode = "CCIP"

params = {
    "locationCode": lCode,
    "deviceCategoryCode": "VIDEOCAM",
    "extension": "mp4",
    "dateFrom": date_from_str,
    "dateTo": date_to_str
}

def download_single_file(filename):
    """Worker function to download a single file"""
    try:
        onc.downloadArchivefile(filename)
        return filename
    except Exception:
        # We don't log this to the text file to prevent spamming it during a major outage.
        # We catch the missing files cleanly in Step 4 anyway!
        return None

def format_vtt_time(seconds):
    """Formats seconds into VTT timestamp format (HH:MM:SS.000)"""
    td = timedelta(seconds=seconds)
    hours, remainder = divmod(td.seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{int(hours):02}:{int(minutes):02}:{int(secs):02}.000"

try:
    # 4. GET THE LIST OF ARCHIVED FILES
    log_message(f"Step 2: Fetching list of available videos from {date_from_str} to {date_to_str} UTC...")
    api_response = onc.getArchivefile(params)
    filenames = api_response.get('files', [])
    
    # === TESTING OVERRIDE ===
    # This slices the list so it only contains 1 file (1 hour's worth).
    # Delete or comment out this line when you are ready for the full 24 hours!
    #filenames = filenames[:1]
    # ========================
    
    if not filenames:
        log_message("WARNING: No new files found for yesterday on the server. Display will loop existing video.")
    else:
        # 5. PARALLEL DOWNLOAD (12 workers)
        log_message(f"Step 3: Found {len(filenames)} files on server. Starting background downloads...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as executor:
            executor.map(download_single_file, filenames)
            
        # 6. GATHER AND SORT FILES
        log_message("Step 4: Downloads complete. Validating files...")
        downloaded_files = [f for f in glob.glob("web_display/*.mp4") if "video_" not in f]
        downloaded_files.sort()
        
        # === REDUNDANCY CHECK ===
        # If less than 12 videos are archived in a given 24 hour window, no new video file will be generated. 
        # This prevents the display from breaking due to a partial download or an ONC outage. 
        # The display will simply continue looping the current video until the next update cycle 
        # (which runs when the bat file is started).
        if len(downloaded_files) < 12:
            log_message(f"WARNING: Only {len(downloaded_files)} of expected files successfully downloaded. Minimum threshold not met.")
            log_message("Aborting update. Display will continue to loop the current video.")
            
            for video in downloaded_files:
                os.remove(video)
            exit() 
        # ========================
        
        # 7. GENERATE WEBVTT & FFMPEG LIST
        log_message("Step 5: File count verified. Generating dynamic subtitles (WebVTT)...")
        unique_id = datetime.now(local_tz).strftime("%H%M%S")
        
        final_video_name = f"video_{date_label}_{unique_id}.mp4"
        final_vtt_name = f"timestamps_{date_label}_{unique_id}.vtt"
        
        vtt_temp_path = "web_display/temp_timestamps.vtt"
        list_file_path = "web_display/ffmpeg_list.txt"
        
        current_video_seconds = 0
        
        with open(vtt_temp_path, "w") as vtt, open(list_file_path, "w") as f_list:
            vtt.write("WEBVTT\n\n") 
            
            for video in downloaded_files:
                filename = os.path.basename(video)
                f_list.write(f"file '{filename}'\n")
                
                try:
                    time_string = filename.split('_')[1].split('.')[0]
                    utc_time = datetime.strptime(time_string, "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
                    epoch_ms = int(utc_time.timestamp() * 1000)
                    
                    start_vtt = format_vtt_time(current_video_seconds)
                    end_vtt = format_vtt_time(current_video_seconds + 300)
                    
                    vtt.write(f"{start_vtt} --> {end_vtt}\n")
                    vtt.write(f"{epoch_ms}\n\n")
                    
                    current_video_seconds += 300
                except Exception as e:
                    log_message(f"WARNING: Could not parse timestamp for {filename}. Error: {e}")

        # 8. STITCH VIDEOS FAST
        log_message("Step 6: Stitching videos together via FFmpeg (this may take a few minutes)...")
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        output_file = "latest_video_temp.mp4"
        
        ffmpeg_cmd = [
            ffmpeg_exe, "-y", "-f", "concat", "-safe", "0", 
            "-i", "ffmpeg_list.txt", "-c", "copy", output_file
        ]
        subprocess.run(ffmpeg_cmd, cwd="web_display", check=True)
        
        # 9. RENAME, UPDATE POINTER, AND CLEANUP
        log_message("Step 7: Video stitched successfully. Finalizing files and cleaning up hard drive...")
        os.replace(f"web_display/{output_file}", f"web_display/{final_video_name}")
        os.replace(vtt_temp_path, f"web_display/{final_vtt_name}")
        
        with open("web_display/playlist.txt", "w") as playlist:
            playlist.write(f"{final_video_name},{final_vtt_name}")
            
        for video in downloaded_files:
            os.remove(video)
        os.remove(list_file_path)
        
        for old_video in glob.glob("web_display/video_*.mp4"):
            if final_video_name not in old_video:
                try: 
                    os.remove(old_video)
                except Exception: 
                    pass 
                
        for old_vtt in glob.glob("web_display/timestamps_*.vtt"):
            if final_vtt_name not in old_vtt:
                try: 
                    os.remove(old_vtt)
                except Exception: 
                    pass
        
        # Log final success!
        log_message(f"SUCCESS: {len(downloaded_files)} videos downloaded and will be seamlessly added to the display at the end of the current video loop!")

except Exception as e:
    log_message(f"ERROR: Process crashed unexpectedly. Details: {e}. Please email Ed Mason (edwardmason@oceannetworks.ca) with this message.")