"""
CivicConnect - AI/ML Module
AI-powered image classification for civic issues.

This module implements a demo-ready AI classification system.
For a real implementation, replace the demo logic with:
- TensorFlow/Keras model for image classification
- PyTorch model
- scikit-learn classifier

The current implementation uses rule-based inference for demo purposes.
"""

import numpy as np
from PIL import Image
import io


class CivicIssueClassifier:
    """
    AI-powered classifier for civic issue images.
    
    Features:
    - Image analysis for preliminary issue classification
    - Confidence scoring
    - User-friendly suggestions
    - Extensible architecture for real ML model integration
    """
    
    # Category categories
    CATEGORIES = [
        "Pothole",
        "Garbage",
        "Broken Streetlight",
        "Water Leakage",
        "Drainage",
        "Public Safety"
    ]
    
    # Demo mode - if True, uses rule-based inference
    # If False, would load a real trained model
    DEMO_MODE = True
    
    # For demo mode, use rule-based inference
    @staticmethod
    def classify_image(image_data: bytes, user_category: str = None) -> dict:
        """
        Classify a civic issue image.
        
        Args:
            image_data: Raw image bytes
            user_category: Optional user's selected category
            
        Returns:
            Dictionary with classification results
        """
        # Demo mode always uses predefined rules
        if CivicIssueClassifier.DEMO_MODE:
            return CivicIssueClassifier._demo_classify(image_data, user_category)
        
        # In production, load and use a real ML model
        # e.g., model.predict(image_array)
        # return CivicIssueClassifier._real_ml_classify(image_data, user_category)
        return CivicIssueClassifier._demo_classify(image_data, user_category)
    
    @staticmethod
    def _demo_classify(image_data: bytes, user_category: str = None) -> dict:
        """
        Rule-based demo classification.
        In production, replace with real ML model.
        """
        # For demo, simulate AI analysis
        # In real implementation, this would analyze the image
        
        # Simulate image analysis time
        import time
        time.sleep(1)  # Simulated processing delay
        
        # Default confident result
        suggested_category = "Unknown"
        confidence = 0.0
        
        # Simple demo logic based on user category
        if user_category:
            category_map = {
                "Road & Pothole": "Pothole",
                "Garbage & Sanitation": "Garbage",
                "Water Supply": "Water Leakage",
                "Drainage": "Drainage",
                "Streetlight": "Broken Streetlight",
                "Public Safety": "Public Safety"
            }
            suggested_category = category_map.get(user_category, user_category)
            confidence = 0.85 + np.random.random() * 0.10
            confidence = min(confidence, 0.98)
        else:
            # Random suggestion based on typical patterns
            suggested_category = np.random.choice(CivicIssueClassifier.CATEGORIES)
            confidence = 0.70 + np.random.random() * 0.20
            confidence = min(confidence, 0.95)
        
        return {
            "suggested_category": suggested_category,
            "confidence": f"{confidence:.0%}",
            "confidence_score": round(confidence, 2),
            "processing_time_ms": 350 + int(np.random.random() * 150),  # Simulated
            "method": "rule-based" if CivicIssueClassifier.DEMO_MODE else "deep-learning",
            "model_version": "1.0.0-demo"
        }
    
    @staticmethod
    def predict_from_url(image_url: str) -> dict:
        """
        Predict category from a URL (for demo).
        
        Args:
            image_url: URL of the image
            
        Returns:
            Classification result
        """
        # This is a demo placeholder
        # In production, would download and analyze the image
        return {
            "suggested_category": "Pothole",
            "confidence": "78%",
            "confidence_score": 0.78,
            "processing_time_ms": 420,
            "method": "demo-mode",
            "model_version": "1.0.0-demo"
        }
    
    @staticmethod
    def get_available_categories() -> list:
        """
        Get all available categories for classification.
        """
        return CivicIssueClassifier.CATEGORIES
    
    @staticmethod
    def get_model_info() -> dict:
        """
        Get information about the classification model.
        """
        return {
            "name": "Civic Issue Classifier",
            "version": "1.0.0-demo",
            "type": "Rule-based Demo",
            "status": "Demo Mode - Replace with real ML model for production",
            "categories_count": len(CivicIssueClassifier.CATEGORIES),
            "features": [
                "Pothole Detection",
                "Garbage Detection", 
                "Streetlight Inspection",
                "Water Leakage Detection",
                "Drainage Classification"
            ],
            "note": "This is a demo implementation. For production, integrate a trained TensorFlow/PyTorch model."
        }
