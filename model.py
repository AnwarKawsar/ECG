import torch
import torch.nn as nn
import torch.nn.functional as F

class ECGModel(nn.Module):
    def __init__(self, num_classes=5):
        super(ECGModel, self).__init__()
        
        # CNN Block
        self.cnn = nn.Sequential(
            # Block 1
            nn.Conv1d(12, 32, kernel_size=7, padding=3),
            nn.BatchNorm1d(32),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Dropout(0.1),
            
            # Block 2
            nn.Conv1d(32, 64, kernel_size=7, padding=3),
            nn.BatchNorm1d(64),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Dropout(0.1),
            
            # Block 3
            nn.Conv1d(64, 128, kernel_size=7, padding=3),
            nn.BatchNorm1d(128),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Dropout(0.1),
            
            # Block 4
            nn.Conv1d(128, 256, kernel_size=7, padding=3),
            nn.BatchNorm1d(256),
            nn.ReLU(),
            nn.MaxPool1d(2),
            nn.Dropout(0.1)
        )
        
        # LSTM
        self.lstm = nn.LSTM(input_size=256, hidden_size=128, 
                            bidirectional=True, batch_first=True)
        
        # Attention
        self.attn_fc = nn.Linear(256, 1)
        
        # Fully Connected
        self.fc = nn.Linear(256, num_classes)

    def forward(self, x):
        # x: [batch, 12, length]
        x = self.cnn(x)
        
        # Prepare for LSTM: [batch, seq_len, features]
        x = x.permute(0, 2, 1) 
        
        x, _ = self.lstm(x)
        
        # Attention
        attn_weights = torch.tanh(self.attn_fc(x))
        attn_weights = F.softmax(attn_weights, dim=1)
        
        # Weighted sum
        x = torch.sum(x * attn_weights, dim=1)
        
        x = self.fc(x)
        return x
