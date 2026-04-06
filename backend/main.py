from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.orm import Session
import os
import json
from dotenv import load_dotenv

import models
from database import engine, Base, get_db
import auth

# Create DB tables natively if they do not exist
Base.metadata.create_all(bind=engine)

load_dotenv()

app = FastAPI(title="AI Explainer API with Auth")

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", "*").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ALGORITHMS_DATA = {
    "Linear Regression": {
        "simple_explanation": "A linear approach to modeling the relationship between a scalar response and one or more explanatory variables.",
        "step_by_step": "1. Plot data points on a graph.\n2. Calculate the line of best fit to minimize distance between points and the line.\n3. Use the line equation (y = mx+b) to make future predictions.",
        "real_world_example": "Predicting house prices based on square footage.",
        "pros_and_cons": "Pros: Very simple to implement and interpret. Cons: Assumes a strict linear relationship; sensitive to outliers."
    },
    "Logistic Regression": {
        "simple_explanation": "A statistical model used for classification, calculating the probability of a binary outcome.",
        "step_by_step": "1. Map output variables to a probability between 0 and 1 using the Sigmoid function.\n2. Set a threshold (e.g., 0.5) to classify into category A or B.\n3. Make predictions based on calculated probability.",
        "real_world_example": "Predicting if an email is Spam or Not Spam.",
        "pros_and_cons": "Pros: Efficient and interpretable. Cons: Assumes linear decision boundary; less effective for complex relationships."
    },
    "Decision Tree": {
        "simple_explanation": "A decision support model that uses a tree-like graph of decisions and their possible consequences.",
        "step_by_step": "1. Start at the root node with the whole dataset.\n2. Choose the best feature to split the data (using Entropy or Gini).\n3. Recursively create branches for each condition until a stopping criterion is met.",
        "real_world_example": "Medical diagnosis: symptoms split patients into possible conditions.",
        "pros_and_cons": "Pros: Highly visual and explainable; handles non-linear data well. Cons: Very prone to overfitting."
    },
    "Random Forest": {
        "simple_explanation": "An ensemble learning method that operates by constructing a multitude of decision trees at training time.",
        "step_by_step": "1. Randomly sample subsets of data (Bootstrapping).\n2. Build a decision tree for each randomized dataset.\n3. Output the mode of the classes (classification) or mean prediction (regression).",
        "real_world_example": "Credit scoring systems that aggregate many small risk factors.",
        "pros_and_cons": "Pros: Extremely accurate; reduces overfitting inherently. Cons: Slow to train; complex and hard to interpret."
    },
    "Support Vector Machine": {
        "simple_explanation": "A supervised machine learning algorithm that tries to find a hyperplane that best separates two classes.",
        "step_by_step": "1. Plot data across N-dimensional space.\n2. Find the optimal line (hyperplane) that creates the widest margin between groups.\n3. Use Kernel trick to add dimensions if data isn't linearly separable.",
        "real_world_example": "Image classification and face recognition.",
        "pros_and_cons": "Pros: Powerful in high dimensional spaces. Cons: High computational cost; tricky to tune hyperparameters."
    },
    "K-Means Clustering": {
        "simple_explanation": "An unsupervised algorithm that groups similar data points into distinct clusters.",
        "step_by_step": "1. Randomly assign K initial centroids.\n2. Assign each data point to its nearest centroid.\n3. Recompute centroids as the mean of points in the cluster.\n4. Repeat until centroids stop moving.",
        "real_world_example": "Customer segmentation for marketing.",
        "pros_and_cons": "Pros: Scales to large datasets beautifully. Cons: Needs K specified explicitly ahead of time; sensitive to initialization."
    }
}

class QuestionRequest(BaseModel):
    algorithm: str
    question: str

class QuizRequest(BaseModel):
    algorithm: str
    difficulty: str

class CustomAlgorithmRequest(BaseModel):
    query: str

class UserCreate(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class ProgressUpdate(BaseModel):
    algorithm: str
    is_completed: bool

@app.post("/signup", response_model=Token)
def signup(user: UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(models.User.username == user.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")
    
    hashed_pass = auth.get_password_hash(user.password)
    new_user = models.User(username=user.username, hashed_password=hashed_pass)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    
    access_token = auth.create_access_token(data={"sub": new_user.username})
    return {"access_token": access_token, "token_type": "bearer"}

@app.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == form_data.username).first()
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    
    access_token = auth.create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer"}

@app.get("/progress")
def get_user_progress(current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    progress_records = db.query(models.UserProgress).filter(models.UserProgress.user_id == current_user.id).all()
    # Map array to hashmap matching frontend efficiency needs
    out = { p.algorithm_name: p.is_completed for p in progress_records }
    return out

@app.post("/progress")
def update_progress(prog: ProgressUpdate, current_user: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    record = db.query(models.UserProgress).filter(
        models.UserProgress.user_id == current_user.id,
        models.UserProgress.algorithm_name == prog.algorithm
    ).first()
    
    if record:
        record.is_completed = prog.is_completed
    else:
        new_prog = models.UserProgress(
            user_id=current_user.id,
            algorithm_name=prog.algorithm,
            is_completed=prog.is_completed
        )
        db.add(new_prog)
    db.commit()
    return {"status": "success"}

@app.get("/algorithms")
def get_algorithms():
    return ALGORITHMS_DATA

@app.post("/custom-algorithm")
async def generate_custom_algorithm(req: CustomAlgorithmRequest):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Gemini API key not configured on backend.")
        
    system_prompt = f"""You are an expert machine learning teacher.
The user wants an explanation for the machine learning algorithm or concept: '{req.query}'.

You MUST strictly format your response as a JSON object with EXACTLY the following four string keys:
- "simple_explanation": A concise, simple beginner-friendly definition mapping to the core concept.
- "step_by_step": A clear step-by-step numbered breakdown of how it works under the hood.
- "real_world_example": A clear real-world analogy or example usage.
- "pros_and_cons": The advantages and disadvantages.

Respond ONLY with valid JSON containing those exact 4 keys.
"""
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        
        response = await client.aio.models.generate_content(
            model='gemini-2.5-flash',
            contents="Generate algorithm breakdown.",
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json"
            )
        )
        import json
        return json.loads(response.text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/explain")
async def ask_question(req: QuestionRequest):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Gemini API key not configured on backend.")
    if req.algorithm not in ALGORITHMS_DATA:
        raise HTTPException(status_code=400, detail="Algorithm not supported.")
        
    system_prompt = f"""You are an expert machine learning teacher.

Explain the given algorithm in:
1. Simple beginner-friendly language
2. Real-world analogy
3. Step-by-step working
4. Mathematical intuition (if needed)
5. Advantages and disadvantages

Avoid jargon unless explained.
Keep response structured and clear.

Algorithm: {req.algorithm}
"""
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        
        response = await client.aio.models.generate_content(
            model='gemini-2.5-flash',
            contents=req.question,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
            )
        )
        return {"answer": response.text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/quiz")
async def generate_quiz(req: QuizRequest):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="Gemini API key not configured on backend.")
    if req.algorithm not in ALGORITHMS_DATA:
        raise HTTPException(status_code=400, detail="Algorithm not supported.")
        
    system_prompt = f"""You are an expert machine learning examining teacher.
Generate exactly 5 multiple choice questions about {req.algorithm}.
Difficulty level: {req.difficulty}.

You MUST strictly format your response as a JSON object with a single root key 'questions'.
Each question must be an object with:
- "question": string
- "options": array of exactly 4 strings
- "answer": integer index (0, 1, 2, or 3) of the correct option in the options array.

Respond ONLY with valid JSON.
"""
    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key)
        
        response = await client.aio.models.generate_content(
            model='gemini-2.5-flash',
            contents="Generate the quiz now.",
            config=types.GenerateContentConfig(
                system_instruction=system_prompt,
                response_mime_type="application/json"
            )
        )
        return json.loads(response.text)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
