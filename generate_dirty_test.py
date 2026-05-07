import os
from PIL import Image, ImageDraw, ImageFont
import random

def create_dirty_pdf(output_path):
    """Generates a 'dirty' scanned-style PDF for stress testing ALCO."""
    pages = []
    
    # Complex Case Content
    content = [
        {
            "header": "IN THE HIGH COURT OF DELHI AT NEW DELHI\n(EXTRAORDINARY ORIGINAL WRIT JURISDICTION)",
            "body": "WRIT PETITION (CIVIL) NO. 8942 OF 2024\n\nIN THE MATTER OF:\nGreen Earth Foundation ...Petitioner\nVersus\nUnion of India & Others ...Respondents\n\nBEFORE:\nHON'BLE MR. JUSTICE SANJEEV KHANNA\nHON'BLE MS. JUSTICE BELA M. TRIVEDI\n\nORDER\nDate: 22nd May, 2026\n\n1. The present petition has been filed by the petitioner foundation seeking urgent directions against the ongoing construction activity in the Eco-Sensitive Zone (ESZ) of the Aravalli Range. It is alleged that the Respondent No. 3 (Mining Department) has issued fresh licenses in violation of the order dated 14.02.2024.\n\n2. Having heard the learned counsel for the parties, we are of the prima facie view that the status quo must be maintained. The Respondent No. 1 (Ministry of Environment) is directed to submit a comprehensive compliance report within 30 days from today.\n"
        },
        {
            "header": "WP(C) 8942/2024 - CONTINUED",
            "body": "3. The State of Haryana is further directed to ensure that no heavy machinery is permitted within a 5km radius of the protected area. The District Magistrate, Gurugram shall be personally responsible for the implementation of this order.\n\n4. A fine of INR 50,00,000 (Rupees Fifty Lakhs) is hereby imposed on the mining contractor for the initial breach, to be deposited with the Delhi High Court Legal Services Committee within 15 days.\n\n5. List this matter for final hearing on 15.07.2026.\n\nSd/-\n(Justice Sanjeev Khanna)\n\nSd/-\n(Justice Bela M. Trivedi)\n"
        }
    ]

    for i, page_data in enumerate(content):
        # Create a large white image (300 DPI A4 size approx)
        width, height = 2480, 3508
        img = Image.new('RGB', (width, height), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        
        # Use default font (since we can't guarantee system fonts, but we'll try to find one)
        try:
            font_header = ImageFont.truetype("arial.ttf", 80)
            font_body = ImageFont.truetype("arial.ttf", 60)
        except:
            font_header = ImageFont.load_default()
            font_body = ImageFont.load_default()

        # Draw text
        draw.multiline_text((200, 200), page_data["header"], font=font_header, fill=(0, 0, 0), align="center")
        draw.multiline_text((200, 800), page_data["body"], font=font_body, fill=(30, 30, 30), spacing=40)

        # ─── ADD "DIRTY" ELEMENTS ───────────────────────────
        
        # 1. Add a "STAMP" (Semi-transparent red)
        stamp_layer = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        stamp_draw = ImageDraw.Draw(stamp_layer)
        stamp_text = "CERTIFIED COPY\nDELHI HIGH COURT"
        stamp_draw.text((1500, 2500), stamp_text, font=font_header, fill=(200, 0, 0, 100))
        img.paste(stamp_layer, (0, 0), stamp_layer)

        # 2. Add some "Grain/Noise"
        pixels = img.load()
        for _ in range(50000):
            x, y = random.randint(0, width-1), random.randint(0, height-1)
            pixels[x, y] = (random.randint(200, 255), random.randint(200, 255), random.randint(200, 255))

        # 3. ROTATE (Skew) - Test the deskewing logic
        angle = random.uniform(-1.5, 1.5)
        img = img.rotate(angle, fillcolor=(255, 255, 255))

        pages.append(img.convert('RGB'))

    # Save as PDF
    pages[0].save(output_path, save_all=True, append_images=pages[1:])
    print(f"Generated dirty test PDF at: {output_path}")

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(__file__), "static", "uploads", "dirty_judgment_test.pdf")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    create_dirty_pdf(out)
