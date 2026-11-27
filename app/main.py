# Import the FastAPI class to create the backend web server
from fastapi import FastAPI

# Create the main FastAPI application instance named 'app'
app = FastAPI(title="AI customer support")


# Decorator that maps GET requests on the '/health' URL path to the function below
@app.get("/health")
def health() -> dict:
    # Return a dictionary (sent as JSON) to confirm the server is alive and running
    return {"status": "ok"}