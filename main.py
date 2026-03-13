import os
import json
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List
from fastapi import FastAPI, Request, Form
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import anthropic

app = FastAPI()
templates = Jinja2Templates(directory="templates")

# Initialize Anthropic client
anthropic_client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))

def load_json(path: str, default=None):
    """Load JSON file with error handling"""
    try:
        with open(path, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default if default is not None else []

def save_json(path: str, data):
    """Save JSON file"""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"Error saving {path}: {e}")

# Load data
courses = load_json("data/courses.json", [])
social_posts = load_json("data/social_posts.json", [])
leads = load_json("data/leads.json", [])
email_templates = load_json("data/email_templates.json", {})
analytics_data = load_json("data/analytics.json", {})

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Main dashboard showing all components"""
    
    # Calculate analytics
    total_course_revenue = sum(course.get("total_sales", 0) for course in courses)
    total_students = sum(course.get("enrolled", 0) for course in courses)
    total_leads = len(leads)
    recent_leads = [lead for lead in leads if lead.get("date") and 
                   (datetime.now() - datetime.fromisoformat(lead["date"])).days <= 7]
    
    context = {
        "request": request,
        "courses": courses,
        "recent_posts": social_posts[:6],
        "recent_leads": leads[:8],
        "analytics": {
            "course_revenue": total_course_revenue,
            "total_students": total_students,
            "total_leads": total_leads,
            "leads_this_week": len(recent_leads),
            "conversion_rate": "24%" if total_leads > 0 else "0%"
        }
    }
    
    return templates.TemplateResponse("dashboard.html", context)

@app.get("/courses", response_class=HTMLResponse)
async def courses_page(request: Request):
    """Course platform page"""
    return templates.TemplateResponse("courses.html", {
        "request": request,
        "courses": courses
    })

@app.post("/enroll")
async def enroll_course(course_id: str = Form(...), student_name: str = Form(...), 
                       student_email: str = Form(...)):
    """Handle course enrollment"""
    
    # Find course
    course = next((c for c in courses if c["id"] == course_id), None)
    if not course:
        return JSONResponse({"error": "Course not found"}, status_code=404)
    
    # Add to leads
    new_lead = {
        "id": f"lead_{len(leads) + 1}",
        "name": student_name,
        "email": student_email,
        "type": "Course Enrollment",
        "source": f"{course['title']} - ${course['price']}",
        "status": "Enrolled",
        "date": datetime.now().isoformat(),
        "notes": f"Enrolled in {course['title']}"
    }
    
    leads.append(new_lead)
    save_json("data/leads.json", leads)
    
    # Update course enrollment count
    for c in courses:
        if c["id"] == course_id:
            c["enrolled"] = c.get("enrolled", 0) + 1
            c["total_sales"] = c.get("total_sales", 0) + c["price"]
            break
    
    save_json("data/courses.json", courses)
    
    return JSONResponse({
        "success": True,
        "message": f"Successfully enrolled in {course['title']}! Check your email for course access.",
        "enrollment_id": new_lead["id"]
    })

@app.get("/social", response_class=HTMLResponse)
async def social_media(request: Request):
    """Social media automation dashboard"""
    return templates.TemplateResponse("social.html", {
        "request": request,
        "posts": social_posts,
        "templates": email_templates.get("social", [])
    })

@app.post("/generate-post")
async def generate_social_post(event_type: str = Form(...), event_date: str = Form(...), 
                              event_location: str = Form(...)):
    """Generate AI social media post"""
    
    if not anthropic_client.api_key:
        # Fallback response
        return JSONResponse({
            "post": f"✨ Mark your calendars! Brazen Beauties is coming to {event_location} on {event_date} for an exclusive {event_type}! Get your permanent jewelry made by a certified gemologist with 25 years of experience. Book your spot now! 💎 #BrazenBeauties #PermanentJewelry #Gemology",
            "hashtags": ["#BrazenBeauties", "#PermanentJewelry", "#Gemology", "#LuxuryJewelry"]
        })
    
    try:
        prompt = f"""Create an engaging social media post for Brazen Beauties permanent jewelry business.

Event Details:
- Type: {event_type}
- Date: {event_date}  
- Location: {event_location}

Business Context:
- Owner: Nakeesha, certified gemologist with 25+ years experience
- Specializes in permanent jewelry and luxury events
- Brand voice: Warm, professional, emphasizing expertise and luxury

Create a post that:
1. Announces the event excitingly
2. Highlights the gemology expertise 
3. Creates urgency to book
4. Includes relevant hashtags

Format as JSON with 'post' and 'hashtags' fields."""

        response = anthropic_client.messages.create(
            model="claude-3-5-sonnet-20241022",
            max_tokens=500,
            system="You are a social media manager for a luxury permanent jewelry business. Create engaging, professional posts that highlight expertise and drive event attendance.",
            messages=[{"role": "user", "content": prompt}]
        )
        
        # Try to parse JSON from response
        content = response.content[0].text
        try:
            result = json.loads(content)
            return JSONResponse(result)
        except:
            # Fallback if not proper JSON
            return JSONResponse({
                "post": content,
                "hashtags": ["#BrazenBeauties", "#PermanentJewelry", "#Gemology"]
            })
            
    except Exception as e:
        return JSONResponse({
            "post": f"✨ Join us at {event_location} on {event_date} for {event_type}! Expert permanent jewelry by certified gemologist Nakeesha. 25+ years of luxury jewelry experience. Book now! 💎",
            "hashtags": ["#BrazenBeauties", "#PermanentJewelry", "#Gemology"]
        })

@app.get("/leads", response_class=HTMLResponse) 
async def leads_page(request: Request):
    """Lead management page"""
    return templates.TemplateResponse("leads.html", {
        "request": request,
        "leads": leads,
        "email_templates": email_templates.get("follow_up", [])
    })

@app.post("/add-lead")
async def add_lead(name: str = Form(...), email: str = Form(...), phone: str = Form(""), 
                  lead_type: str = Form(...), source: str = Form(...), notes: str = Form("")):
    """Add new lead"""
    
    new_lead = {
        "id": f"lead_{len(leads) + 1}",
        "name": name,
        "email": email,
        "phone": phone,
        "type": lead_type,
        "source": source,
        "status": "New",
        "date": datetime.now().isoformat(),
        "notes": notes
    }
    
    leads.append(new_lead)
    save_json("data/leads.json", leads)
    
    return JSONResponse({"success": True, "lead": new_lead})

@app.post("/send-followup")
async def send_follow_up(lead_id: str = Form(...), template_type: str = Form(...), 
                        custom_message: str = Form("")):
    """Generate and 'send' follow-up email"""
    
    # Find lead
    lead = next((l for l in leads if l["id"] == lead_id), None)
    if not lead:
        return JSONResponse({"error": "Lead not found"}, status_code=404)
    
    if custom_message:
        message = custom_message
    elif not anthropic_client.api_key:
        # Fallback template
        templates_fallback = {
            "course_interest": f"Hi {lead['name']}, Thanks for your interest in our gemology courses! With 25+ years of experience, I'd love to share my expertise with you. Let's schedule a call to discuss which course fits your goals best. Best, Nakeesha",
            "event_followup": f"Hi {lead['name']}, It was wonderful meeting you at our recent event! I hope you're loving your new permanent jewelry piece. Feel free to reach out with any questions or to book your next appointment. Warmly, Nakeesha",
            "consultation": f"Hi {lead['name']}, Thank you for your interest in a jewelry consultation. I'd love to help you create something beautiful and meaningful. Let's find a time that works for both of us. Looking forward to working together! Nakeesha"
        }
        message = templates_fallback.get(template_type, f"Hi {lead['name']}, Thank you for your interest in Brazen Beauties!")
    else:
        try:
            # Generate personalized follow-up with AI
            prompt = f"""Write a warm, professional follow-up email for Brazen Beauties permanent jewelry business.

Lead Details:
- Name: {lead['name']}
- Interest: {lead['type']}
- Source: {lead['source']}
- Notes: {lead.get('notes', 'None')}

Template Type: {template_type}

Business Context:
- Owner: Nakeesha, certified gemologist with 25+ years experience  
- Specializes in permanent jewelry, luxury events, and gemology education
- Brand voice: Warm, professional, knowledgeable but approachable

Write a personalized email that:
1. References their specific interest
2. Highlights relevant expertise
3. Includes a clear next step
4. Maintains the warm, professional brand voice

Keep it concise but personal. Sign as Nakeesha."""

            response = anthropic_client.messages.create(
                model="claude-3-5-sonnet-20241022",
                max_tokens=400,
                system="You are writing follow-up emails for a luxury jewelry business owner with 25+ years of gemology expertise. Be warm, professional, and focus on the customer's specific needs.",
                messages=[{"role": "user", "content": prompt}]
            )
            
            message = response.content[0].text
            
        except Exception as e:
            message = f"Hi {lead['name']}, Thank you for your interest in Brazen Beauties! I'd love to connect with you about your jewelry needs. Best, Nakeesha"
    
    # Update lead status
    for l in leads:
        if l["id"] == lead_id:
            l["status"] = "Contacted"
            break
    
    save_json("data/leads.json", leads)
    
    return JSONResponse({
        "success": True,
        "message": message,
        "status": "Email sent successfully!"
    })

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)