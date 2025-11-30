import torch
from model import ECGModel

try:
    model = ECGModel()
    state_dict = torch.load('best_model.pth', map_location=torch.device('cpu'))
    
    # Handle if state_dict is nested
    if 'state_dict' in state_dict:
        state_dict = state_dict['state_dict']
    elif 'model_state_dict' in state_dict:
        state_dict = state_dict['model_state_dict']
        
    model.load_state_dict(state_dict)
    print("Model loaded successfully!")
    model.eval()
    
    # Test inference
    dummy_input = torch.randn(1, 12, 1000)
    output = model(dummy_input)
    print("Inference output shape:", output.shape)
    
except Exception as e:
    print(f"Error: {e}")
