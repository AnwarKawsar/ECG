import torch

try:
    # Try loading as a full model
    model = torch.load('best_model.pth', map_location=torch.device('cpu'))
    print("Type:", type(model))
    
    if isinstance(model, dict):
        print("Keys:", list(model.keys()))
        for key, value in model.items():
             print(f"{key}: {value.shape}")
    else:
        print("Model Structure:")
        print(model)
        
except Exception as e:
    print(f"Error loading model: {e}")
