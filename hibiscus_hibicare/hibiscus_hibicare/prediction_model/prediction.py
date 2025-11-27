import tensorflow as tf
from tensorflow.keras.preprocessing import image
from PIL import Image, ImageOps
from tensorflow.keras.applications.mobilenet_v2 import preprocess_input
import numpy as np
import sys
import os

# Define constants
MODEL_SAVE_PATH = 'prediction_model/hibiscus_disease_model.keras'
IMAGE_SIZE = (224, 224)
CLASS_NAMES = ['Bacterial Blight', 'Healthy', 'Leaf Scorch', 'Root Rot']
CONFIDENCE_THRESHOLD = 0.60

# --- 1. Load the trained model ---
# Load the model only once when the application starts
try:
    model = tf.keras.models.load_model(MODEL_SAVE_PATH)
    print("Model loaded successfully.")
except Exception as e:
    print(f"Error loading model: {e}")
    sys.exit("Make sure you have trained the model and the file 'hibiscus_disease_model.keras' exists in the 'prediction_model' directory.")

# --- 2. Define prediction and recommendation functions ---
def _prepare_image_keep_aspect(image_path):
    """
    Load an image, correct EXIF orientation, preserve aspect ratio by padding,
    resize to IMAGE_SIZE, and return a batch of 1 ready for the model.
    """
    # Load with PIL to control resizing/padding and EXIF orientation
    pil_img = Image.open(image_path).convert('RGB')
    pil_img = ImageOps.exif_transpose(pil_img)

    # Preserve aspect ratio: letterbox into square canvas
    target_w, target_h = IMAGE_SIZE[1], IMAGE_SIZE[0]
    src_w, src_h = pil_img.size
    scale = min(target_w / src_w, target_h / src_h)
    new_w, new_h = int(round(src_w * scale)), int(round(src_h * scale))
    resized = pil_img.resize((new_w, new_h), Image.BILINEAR)

    # Create canvas and paste centered
    canvas = Image.new('RGB', (target_w, target_h), (0, 0, 0))
    offset = ((target_w - new_w) // 2, (target_h - new_h) // 2)
    canvas.paste(resized, offset)

    # Convert to array and preprocess for MobileNetV2
    arr = image.img_to_array(canvas)
    arr = np.expand_dims(arr, axis=0)
    processed = preprocess_input(arr)
    return processed

def predict_disease(image_path):
    """
    Predicts the disease from an image and provides a recommendation.
    """
    try:
        # Load and preprocess the image (preserve aspect ratio with padding)
        processed_img = _prepare_image_keep_aspect(image_path)
        
        # Make a prediction
        predictions = model.predict(processed_img)
        predicted_class_index = np.argmax(predictions[0])
        predicted_class_name = CLASS_NAMES[predicted_class_index]
        top_prob = float(predictions[0][predicted_class_index])
        confidence = top_prob * 100

        # If not confident, return a clear message for non-leaf images
        if top_prob < CONFIDENCE_THRESHOLD:
            return {
                'disease_name': 'Unrecognized Image',
                'accuracy': 'N/A',
                'recommendation': [
                    'The image does not appear to be a clear hibiscus leaf or a known condition.',
                    'Upload a sharp photo of a single hibiscus leaf on a plain background.',
                    'Ensure good lighting and avoid blur.'
                ]
            }
        
        recommendation_info = get_recommendations(predicted_class_name)

        return {
            'disease_name': predicted_class_name,
            'accuracy': f"{confidence:.2f}",
            'recommendation': recommendation_info['treatment']
        }

    except Exception as e:
        print(f"Prediction Error: {e}")
        return {
            'disease_name': 'Unknown',
            'accuracy': 'N/A',
            'recommendation': ['Could not analyze the image. Please try another one.']
        }

def get_recommendations(disease):
    """
    Provides a treatment recommendation based on the predicted disease.
    """
    recommendations = {
        'Bacterial Blight': {
            'description': "This disease is caused by the bacterium Xanthomonas. It leads to leaf spots, wilting, and can stunt plant growth.",
            'treatment': [
                "Remove and destroy all affected plant parts (leaves, stems).",
                "Improve air circulation by pruning.",
                "Avoid overhead watering to keep foliage dry.",
                "Apply a copper-based fungicide or bactericide."
            ]
        },
        'Root Rot': {
            'description': "Root rot is a fungal disease caused by overly wet conditions. The roots turn soft and brown, and the plant's leaves may yellow and wilt.",
            'treatment': [
                "Reduce watering frequency; ensure the soil drains well.",
                "Repot the plant in fresh, well-draining soil and a clean pot.",
                "Trim any soft, mushy, or dark roots with sterilized shears.",
                "Apply a fungicide specifically for root rot to the soil."
            ]
        },
        'Leaf Scorch': {
            'description': "This condition is often caused by environmental stress, such as a lack of water, excessive heat, or poor soil conditions. It appears as browning or 'burning' on the leaf edges.",
            'treatment': [
                "Ensure the plant is properly watered, especially during hot periods.",
                "Move the plant to a location with partial shade to protect it from harsh, direct sun.",
                "Check for proper soil moisture and nutrient levels.",
                "Remove the scorched leaves to help the plant redirect energy to new growth."
            ]
        },
        'Healthy': {
            'description': "Your plant appears to be healthy. Keep up the good work!",
            'treatment': [
                "Continue with a regular watering and fertilization schedule.",
                "Provide adequate sunlight and good air circulation.",
                "Regularly inspect the plant for any signs of pests or disease."
            ]
        }
    }
    
    return recommendations.get(disease, {
        'description': 'Information not available for this condition.',
        'treatment': ['No specific recommendations.']
    })

if __name__ == "__main__":
    # This block is for testing the script directly and will not run when imported by Flask
    import os
    sample_image_path = 'path/to/your/test/image.jpg'
    
    if os.path.exists(sample_image_path):
        predicted_info = predict_disease(sample_image_path)
        print("\n--- Prediction Results ---")
        print(f"Predicted Condition: {predicted_info['disease_name']}")
        print(f"Confidence: {predicted_info['accuracy']}%")
        print("\n--- Recommendations ---")
        for step in predicted_info['recommendation']:
            print(f"- {step}")
    else:
        print(f"Test image not found at {sample_image_path}. Skipping test.")
